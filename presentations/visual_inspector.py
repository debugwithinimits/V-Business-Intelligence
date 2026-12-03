"""Slide-level Visual Inspection System for PPTX presentations."""
from pathlib import Path
from typing import Any, Dict, List, Optional

from pptx import Presentation

from presentations.quality_checker import _boxes_overlap, contrast_ratio
from presentations.template_universe import THEME_BY_ID


def inspect_pptx_visually(
    pptx_path: Path,
    deck_spec: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Perform slide-by-slide visual audit of a generated PPTX file."""
    if not pptx_path.exists():
        raise FileNotFoundError(f"PPTX not found: {pptx_path}")

    prs = Presentation(str(pptx_path))
    slide_w = prs.slide_width
    slide_h = prs.slide_height
    theme = THEME_BY_ID.get((deck_spec or {}).get("theme_id", ""))
    slides_meta = (deck_spec or {}).get("slides", [])

    slide_reports: List[Dict[str, Any]] = []
    total_issues = 0
    prev_layout = None

    for s_idx, slide in enumerate(prs.slides, start=1):
        issues: List[Dict[str, str]] = []
        boxes: List[tuple[int, int, int, int]] = []
        font_sizes: List[float] = []
        word_count = 0
        has_chart = False
        has_table = False
        content_shapes = 0

        for shp in slide.shapes:
            is_bg_rect = shp.width >= slide_w * 0.92 and shp.height >= slide_h * 0.92
            if not is_bg_rect and shp.width > 0 and shp.height > 0:
                content_shapes += 1
                boxes.append((shp.left, shp.top, shp.left + shp.width, shp.top + shp.height))

            # Alignment & margin check (0.35 in margin = ~320000 EMU)
            if not is_bg_rect and (shp.left < 0 or (shp.left + shp.width) > slide_w + 91440 or shp.top < 0 or (shp.top + shp.height) > slide_h + 91440):
                issues.append({"type": "alignment_or_clipping", "detail": "Object extends outside slide boundaries."})

            if shp.has_chart:
                has_chart = True
                if not shp.chart.has_title or not shp.chart.chart_title.text_frame.text.strip():
                    issues.append({"type": "poor_chart_labels", "detail": "Chart lacks a descriptive title."})

            if shp.has_table:
                has_table = True

            if shp.has_text_frame:
                tf = shp.text_frame
                txt = tf.text.strip()
                word_count += len(txt.split())
                for p in tf.paragraphs:
                    if p.font.size:
                        font_sizes.append(p.font.size.pt)
                w_in = max(0.5, shp.width / 914400.0)
                h_in = max(0.2, shp.height / 914400.0)
                chars_per_line = max(18, int(w_in * 11))
                est_lines = sum(max(1, (len(p.text) // chars_per_line) + 1) for p in tf.paragraphs)
                max_lines = max(1, int(h_in * 3.3))
                if est_lines > max_lines and len(txt) > 85:
                    issues.append({"type": "text_overflow", "detail": f"Estimated {est_lines} lines in {max_lines}-line box."})

        # Overlap detection
        overlap_found = False
        for i in range(len(boxes)):
            for j in range(i + 1, len(boxes)):
                if _boxes_overlap(boxes[i], boxes[j]):
                    overlap_found = True
                    break
            if overlap_found:
                break
        if overlap_found:
            issues.append({"type": "overlapping_objects", "detail": "Two or more shapes overlap on this slide."})

        # Weak typography hierarchy check
        if len(font_sizes) >= 2:
            ratio = max(font_sizes) / max(1.0, min(font_sizes))
            if ratio < 1.3:
                issues.append({"type": "weak_typography_hierarchy", "detail": f"Title/body font ratio is {ratio:.2f}x (< 1.3x)."})

        # Excessive text or empty/weak slide
        if word_count > 125:
            issues.append({"type": "excessive_text", "detail": f"Slide has {word_count} words (> 125)."})
        elif s_idx > 1 and word_count < 8 and not has_chart and not has_table:
            issues.append({"type": "weak_or_empty_slide", "detail": f"Content slide has only {word_count} words and no chart/table."})

        # Contrast check
        if theme:
            cr = contrast_ratio(theme.text_hex, theme.bg_hex)
            if cr < 4.5:
                issues.append({"type": "low_contrast", "detail": f"Theme contrast {cr}:1 is below WCAG AA (4.5:1)."})

        # Repeated layout check
        if s_idx >= 2 and s_idx - 2 < len(slides_meta):
            cur_layout = slides_meta[s_idx - 2].get("layout_id")
            if cur_layout and cur_layout == prev_layout:
                issues.append({"type": "repeated_layout", "detail": f"Consecutive use of layout '{cur_layout}'."})
            prev_layout = cur_layout

        total_issues += len(issues)
        slide_reports.append({
            "slide": s_idx,
            "content_shapes": content_shapes,
            "word_count": word_count,
            "has_chart": has_chart,
            "has_table": has_table,
            "issues": issues,
            "passed": len(issues) == 0,
        })

    visual_score = max(0, 100 - total_issues * 7)
    return {
        "filepath": str(pptx_path),
        "slide_count": len(prs.slides),
        "visual_score": visual_score,
        "total_issues": total_issues,
        "slides": slide_reports,
    }
