"""Automated Presentation Quality Control Engine."""
import re
from typing import Any, Dict, List, Optional

from pptx import Presentation

from presentations.template_universe import THEME_BY_ID


def _hex_to_rgb(hex_str: str) -> tuple[int, int, int]:
    h = hex_str.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def _relative_luminance(rgb: tuple[int, int, int]) -> float:
    def _chan(c: int) -> float:
        s = c / 255.0
        return s / 12.92 if s <= 0.03928 else ((s + 0.055) / 1.055) ** 2.4

    r, g, b = rgb
    return 0.2126 * _chan(r) + 0.7152 * _chan(g) + 0.0722 * _chan(b)


def contrast_ratio(hex1: str, hex2: str) -> float:
    l1 = _relative_luminance(_hex_to_rgb(hex1))
    l2 = _relative_luminance(_hex_to_rgb(hex2))
    lighter, darker = max(l1, l2), min(l1, l2)
    return round((lighter + 0.05) / (darker + 0.05), 2)


def _boxes_overlap(a: tuple[int, int, int, int], b: tuple[int, int, int, int]) -> bool:
    ax1, ay1, ax2, ay2 = a
    bx1, by1, bx2, by2 = b
    # Ignore valid nesting (container card enclosing a textbox)
    a_contains_b = ax1 <= bx1 and ay1 <= by1 and ax2 >= bx2 and ay2 >= by2
    b_contains_a = bx1 <= ax1 and by1 <= ay1 and bx2 >= ax2 and by2 >= ay2
    if a_contains_b or b_contains_a:
        return False
    # Ignore tiny border touches (< 0.08 in = ~73000 EMU)
    tol = 73000
    return (ax1 + tol < bx2) and (ax2 - tol > bx1) and (ay1 + tol < by2) and (ay2 - tol > by1)


def audit_presentation(
    pptx_path: Optional[str] = None,
    deck_spec: Optional[Dict[str, Any]] = None,
    expected_finance: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Run 11-dimension automated quality audit on a deck spec and/or exported PPTX."""
    issues: List[Dict[str, Any]] = []
    score = 100

    def add_issue(slide_no: int, category: str, severity: str, message: str, fix: str) -> None:
        nonlocal score
        penalty = {"high": 10, "medium": 5, "low": 2}.get(severity, 3)
        score = max(0, score - penalty)
        issues.append({
            "slide": slide_no,
            "category": category,
            "severity": severity,
            "message": message,
            "actionable_fix": fix,
        })

    # 1. Theme Contrast Check
    theme_id = (deck_spec or {}).get("theme_id", "obsidian_emerald")
    theme = THEME_BY_ID.get(theme_id)
    if theme:
        cr = contrast_ratio(theme.text_hex, theme.bg_hex)
        if cr < 4.5:
            add_issue(0, "low_contrast", "high", f"Theme '{theme.name}' text/bg contrast is {cr}:1 (< 4.5:1 WCAG AA).", "Switch to a higher-contrast text or background hex.")

    # 2. Spec-level Checks (excessive text, unreadable charts, missing units, citations, financial consistency)
    slides = (deck_spec or {}).get("slides", [])
    for idx, s in enumerate(slides, start=2):
        bullets = s.get("bullets", [])
        if len(bullets) > 7:
            add_issue(idx, "excessive_text", "medium", f"Slide '{s.get('title', idx)}' has {len(bullets)} bullets (max 6 recommended).", "Split into two slides or summarize into 4-5 concise bullets.")
        total_words = sum(len(str(b).split()) for b in bullets)
        if total_words > 110:
            add_issue(idx, "excessive_text", "medium", f"Slide '{s.get('title', idx)}' has {total_words} words (> 110).", "Trim bullet copy to < 15 words per bullet and move detail to speaker notes.")

        # Quantitative claims without source/assumption tag or citation
        joined = " ".join(str(b) for b in bullets)
        has_pct_or_num = bool(re.search(r"\b\d+(\.\d+)?%|\b(INR|USD|\$)\s?\d+", joined))
        has_source_hint = any(k in joined.lower() for k in ("source", "[", "assumption", "estimate", "verified", "engine"))
        if has_pct_or_num and not has_source_hint and not s.get("citations"):
            add_issue(idx, "unsupported_claims", "low", f"Slide '{s.get('title', idx)}' cites numbers without a source or assumption label.", "Append [Source, p.X] or label as 'Working Assumption'.")

        chart = s.get("chart")
        if chart:
            if not chart.get("title"):
                add_issue(idx, "unreadable_charts", "medium", "Chart is missing a title.", "Add a descriptive chart title including units.")
            if not chart.get("unit") and not any(u in str(chart.get("title", "")).lower() for u in ("inr", "usd", "%", "units", "lakhs", "months")):
                add_issue(idx, "missing_units_labels", "low", f"Chart '{chart.get('title', '')}' does not specify units.", "Include units such as (INR), (%), or (Units) in the chart title or unit field.")
            if len(chart.get("labels", [])) > 12:
                add_issue(idx, "unreadable_charts", "medium", "Chart has > 12 categories.", "Aggregate data into quarterly or annual buckets.")

        # Financial figure consistency check
        if expected_finance and "financ" in str(s.get("title", "")).lower():
            rev = expected_finance.get("total_revenue")
            if isinstance(rev, (int, float)) and rev > 0:
                if f"{rev:,.0f}" not in joined and str(int(rev)) not in joined and "verified" not in joined.lower():
                    add_issue(idx, "inconsistent_financial_figures", "medium", "Financial slide does not match verified Financial Studio revenue.", "Sync financial slide values directly from Financial Studio.")

    # 3. PPTX Shape-Level Checks (overflow, overlapping objects, alignment, inconsistent typography)
    if pptx_path:
        prs = Presentation(pptx_path)
        fonts_used = set()
        for s_idx, slide in enumerate(prs.slides, start=1):
            boxes: List[tuple[int, int, int, int]] = []
            for shape in slide.shapes:
                if shape.width and shape.height:
                    # Skip full-slide background rectangles
                    if shape.width < prs.slide_width * 0.9 or shape.height < prs.slide_height * 0.9:
                        boxes.append((shape.left, shape.top, shape.left + shape.width, shape.top + shape.height))
                if shape.left < 0 or (shape.left + shape.width) > prs.slide_width + 91440:
                    add_issue(s_idx, "poor_alignment", "medium", "Shape extends beyond slide horizontal bounds.", "Constrain shape left/width inside 13.333 in slide.")
                if shape.has_text_frame:
                    tf = shape.text_frame
                    for p in tf.paragraphs:
                        if p.font.name:
                            fonts_used.add(p.font.name)
                    w_in = max(0.5, shape.width / 914400.0)
                    h_in = max(0.2, shape.height / 914400.0)
                    chars_per_line = max(18, int(w_in * 11))
                    est_lines = sum(max(1, (len(p.text) // chars_per_line) + 1) for p in tf.paragraphs)
                    max_lines = max(1, int(h_in * 3.3))
                    if est_lines > max_lines and len(tf.text) > 85:
                        add_issue(s_idx, "text_overflow", "high", f"Text frame overflow (~{est_lines} lines in {max_lines}-line box).", "Shorten text or split across slides.")

            # Pairwise overlap check
            for i in range(len(boxes)):
                for j in range(i + 1, len(boxes)):
                    if _boxes_overlap(boxes[i], boxes[j]):
                        add_issue(s_idx, "overlapping_objects", "medium", "Two slide objects have overlapping bounding boxes.", "Adjust layout spacing or switch to a split/grid layout.")
                        break

        if len(fonts_used) > 3:
            add_issue(0, "inconsistent_typography", "low", f"{len(fonts_used)} font families detected ({sorted(fonts_used)}).", "Limit deck typography to 1-2 theme fonts.")

    # 6-Dimension Deterministic Scoring (never arbitrary AI confidence)
    visual_penalties = sum(10 if i["severity"] == "high" else 5 for i in issues if i["category"] in ("low_contrast", "text_overflow", "overlapping_objects", "poor_alignment", "inconsistent_typography", "excessive_text"))
    visual_quality = max(0, 100 - visual_penalties)

    # Narrative quality: checks presence of problem, solution, market/evidence, finance, roadmap/risk, conclusion
    all_titles = " ".join(str(s.get("title", "")).lower() for s in slides)
    beats_hit = sum(1 for kw in ("problem", "market", "solution", "financ", "road", "risk", "conclu", "impact") if kw in all_titles or any(kw in str(s.get("beat", "")).lower() for s in slides))
    narrative_quality = min(100, int((beats_hit / 5.0) * 100)) if slides else 40

    # Evidence quality: citations or explicit assumption tags
    ev_penalties = sum(6 for i in issues if i["category"] in ("unsupported_claims", "missing_units_labels", "unreadable_charts"))
    has_cites = bool((deck_spec or {}).get("citations")) or any(s.get("citations") for s in slides)
    evidence_quality = max(0, min(100, (95 if has_cites else 80) - ev_penalties))

    # Financial consistency
    fin_penalties = sum(20 for i in issues if i["category"] == "inconsistent_financial_figures")
    financial_consistency = max(0, 100 - fin_penalties)

    # Audience suitability: slide count & density fit
    audience_suitability = 95 if 3 <= len(slides) <= 15 else 75

    # Presentation readiness: speaker notes & zero high-severity blockers
    notes_count = sum(1 for s in slides if s.get("notes"))
    notes_ratio = (notes_count / len(slides)) if slides else 0.0
    high_count = sum(1 for i in issues if i["severity"] == "high")
    presentation_readiness = max(0, min(100, int(70 + notes_ratio * 30) - high_count * 15))

    dimensions = {
        "visual_quality": visual_quality,
        "narrative_quality": narrative_quality,
        "evidence_quality": evidence_quality,
        "financial_consistency": financial_consistency,
        "audience_suitability": audience_suitability,
        "presentation_readiness": presentation_readiness,
    }
    overall_score = round(sum(dimensions.values()) / len(dimensions))

    return {
        "quality_score": overall_score,
        "overall_score": overall_score,
        "dimensions": dimensions,
        "issue_count": len(issues),
        "issues": issues,
        "passed": overall_score >= 75 and high_count == 0,
    }
