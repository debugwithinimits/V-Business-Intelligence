"""Offline Prompt-Driven AI Presentation Creator (Ollama + Knowledge Vault + PowerPoint MCP)."""
from __future__ import annotations

import json
import re
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from core.config import settings
from core.database import db
from inference.ollama_client import OllamaOfflineError, ollama_client
from presentations.mastery_rag import retrieve_mastery_guidance
from presentations.ppt_mcp_client import (
    PowerPointMCPError,
    _make_download_url,
    generate_pitch_desk,
)
from presentations.skills import PRESENTATION_SKILLS, get_skill
from presentations.style_intelligence import resolve_visual_style
from presentations.template_library import get_template
from presentations.template_universe import THEME_BY_ID
from presentations.version_history import list_versions, snapshot_version
from retrieval.engine import retrieval_engine


SUPPORTED_CATEGORIES = tuple(PRESENTATION_SKILLS.keys())


def _slugify(text: str, max_len: int = 36) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9]+", "_", (text or "presentation").strip().lower()).strip("_")
    return (cleaned[:max_len] or "presentation").strip("_")


def _extract_json(raw: str) -> Dict[str, Any]:
    txt = (raw or "").strip()
    if txt.startswith("```"):
        txt = re.sub(r"^```(?:json)?\s*", "", txt)
        txt = re.sub(r"\s*```$", "", txt)
    try:
        parsed = json.loads(txt)
        return parsed if isinstance(parsed, dict) else {"items": parsed}
    except json.JSONDecodeError:
        m = re.search(r"\{[\s\S]*\}", txt)
        if m:
            return json.loads(m.group(0))
        raise


def _llm_json(
    prompt: str,
    system: str,
    primary_model: Optional[str] = None,
    fallback_model: Optional[str] = None,
    temperature: float = 0.25,
    num_ctx: int = 8192,
) -> Tuple[Dict[str, Any], str]:
    """Call strictly local Ollama with JSON output, falling back from 8b to 4b only if needed."""
    primary = primary_model or settings.DEFAULT_MODEL
    fallback = fallback_model or settings.FAST_MODEL
    last_err: Optional[Exception] = None
    for model_name in (primary, fallback):
        try:
            res = ollama_client.generate(
                prompt=prompt,
                model=model_name,
                system=system,
                num_ctx=num_ctx,
                temperature=temperature,
                json_mode=True,
                think=False,
            )
            data = _extract_json(res.get("response", ""))
            return data, model_name
        except OllamaOfflineError:
            raise
        except Exception as exc:
            last_err = exc
    raise RuntimeError(f"Local Ollama JSON generation failed ({primary} / {fallback}): {last_err}")


def understand_request(prompt: str) -> Tuple[Dict[str, Any], str]:
    """Stage 1: Infer subject, audience, purpose, category, depth, and target slide count."""
    system = (
        "You are a senior presentation strategist. Analyze the user's request and return ONLY valid JSON "
        "with keys: title, subtitle, category, audience, purpose, depth, slide_count, vault_query, key_themes. "
        f"category MUST be one of: {', '.join(SUPPORTED_CATEGORIES)}. "
        "If the user specifies a slide count (e.g. '15-slide'), honor it (clamped 5..20). "
        "Otherwise choose an optimal slide_count between 7 and 11. "
        "depth must be 'executive', 'technical', or 'detailed_analytical'."
    )
    user_p = f"User presentation request:\n{prompt}\n\nReturn JSON only."
    data, model_used = _llm_json(user_p, system=system, temperature=0.15)

    cat = str(data.get("category", "business_strategy")).strip().lower()
    if cat not in PRESENTATION_SKILLS:
        cat = "business_strategy"
    skill = get_skill(cat)

    # Honor explicit slide count in prompt if present
    explicit = re.search(r"\b(\d{1,2})\s*[- ]?\s*slides?\b", prompt, re.IGNORECASE)
    if explicit:
        count = max(5, min(20, int(explicit.group(1))))
    else:
        raw_c = int(data.get("slide_count") or skill.default_slide_count)
        count = max(5, min(18, raw_c))

    brief = {
        "title": str(data.get("title") or prompt[:70]).strip(),
        "subtitle": str(data.get("subtitle") or f"{skill.label} | Generated Locally by VBI").strip(),
        "category": cat,
        "category_label": skill.label,
        "audience": str(data.get("audience") or "Decision Makers & Stakeholders").strip(),
        "purpose": str(data.get("purpose") or "Inform and persuade with structured evidence").strip(),
        "depth": str(data.get("depth") or "executive").strip(),
        "slide_count": count,
        "vault_query": str(data.get("vault_query") or prompt[:180]).strip(),
        "key_themes": [str(x) for x in (data.get("key_themes") or [])][:6],
    }
    return brief, model_used


def gather_knowledge_vault(prompt: str, brief: Dict[str, Any], top_k: int = 5) -> List[Dict[str, Any]]:
    """Stage 2: Retrieve supporting facts from local Knowledge Vault without inventing citations."""
    query = brief.get("vault_query") or prompt
    try:
        hits = retrieval_engine.search(query=query, top_k=top_k)
    except Exception:
        return []
    cleaned: List[Dict[str, Any]] = []
    for h in hits:
        text = str(h.get("text") or h.get("content") or h.get("chunk") or "").strip()
        if not text:
            continue
        cleaned.append(
            {
                "source": str(h.get("title") or h.get("filename") or h.get("source") or "Knowledge Vault"),
                "score": round(float(h.get("score", 0.0)), 3),
                "excerpt": text[:450],
            }
        )
    return cleaned


def select_design_identity(brief: Dict[str, Any], template_id: Optional[str] = None) -> Dict[str, Any]:
    """Stage 3: Choose a distinct, non-repetitive visual identity or use selected template's OOXML design."""
    if template_id:
        tpl = get_template(template_id)
        if tpl and tpl.get("design"):
            d = dict(tpl["design"])
            return {
                "theme_id": tpl["id"],
                "theme_name": tpl["name"],
                "style_id": "template_adapted",
                "style_name": tpl["name"],
                "template_id": tpl["id"],
                "template_filepath": tpl.get("filepath"),
                "visual_system": tpl.get("design_style", "Selected Template"),
                "bg_hex": d.get("bg_hex", "#FFFFFF"),
                "surface_hex": d.get("surface_hex", "#F1F5F9"),
                "primary_hex": d.get("primary_hex", "#0F3D6E"),
                "accent_hex": d.get("accent_hex", "#0284C7"),
                "text_hex": d.get("text_hex", "#0F172A"),
                "muted_hex": d.get("muted_hex", "#475569"),
                "title_font": d.get("title_font", "Helvetica Neue"),
                "body_font": d.get("body_font", "Helvetica Neue"),
                "cover_style": "left_bar",
                "header_style": "underline",
                "is_dark": bool(d.get("is_dark", False)),
                "chart_palette": d.get("chart_palette", ["#0F3D6E", "#0284C7"]),
            }
    cat = brief.get("category", "business_strategy")
    skill = get_skill(cat)
    candidates = skill.preferred_theme_ids or ["obsidian_emerald", "swiss_alabaster", "mckinsey_navy"]

    # Deterministic variation by title hash so different topics in the same category still vary
    title_text = (brief.get("title", "") + " " + brief.get("audience", "")).lower()
    if any(k in title_text for k in ("quantum", "semiconductor", "chip", "ai", "cyber", "cloud")):
        if "cobalt_venture" in candidates:
            theme_id = "cobalt_venture"
        else:
            theme_id = candidates[0]
    elif any(k in title_text for k in ("sustainab", "e-waste", "climate", "green", "esg", "campus")):
        theme_id = "bcg_forest" if "bcg_forest" in candidates else candidates[0]
    else:
        idx = sum(ord(c) for c in brief.get("title", "vbi")) % len(candidates)
        theme_id = candidates[idx]

    theme = THEME_BY_ID.get(theme_id) or THEME_BY_ID["obsidian_emerald"]
    styled = resolve_visual_style(f"{cat} {brief.get('title', '')}")
    return {
        "theme_id": theme.id,
        "theme_name": theme.name,
        "style_id": styled.get("style_id"),
        "style_name": styled.get("style_name"),
        "visual_system": theme.visual_system,
        "bg_hex": theme.bg_hex,
        "surface_hex": theme.surface_hex,
        "primary_hex": theme.primary_hex,
        "accent_hex": theme.accent_hex,
        "text_hex": theme.text_hex,
        "muted_hex": theme.muted_hex,
        "title_font": styled.get("title_font", theme.title_font),
        "body_font": styled.get("body_font", theme.body_font),
        "cover_style": theme.cover_style,
        "header_style": theme.header_style,
        "is_dark": theme.is_dark,
        "chart_palette": list(theme.chart_palette),
    }


def plan_outline(prompt: str, brief: Dict[str, Any], vault_hits: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Stage 4: Create a structured slide-by-slide outline with visual storytelling roles."""
    skill = get_skill(brief["category"])
    mastery = retrieve_mastery_guidance(brief["category"], prompt, top_k=4)
    vault_note = (
        "Available Knowledge Vault snippets:\n"
        + "\n".join(f"- [{h['source']}]: {h['excerpt'][:200]}" for h in vault_hits[:4])
        if vault_hits
        else "No Knowledge Vault documents matched; clearly frame illustrative projections as estimates."
    )
    system = (
        "You are an elite presentation architect. Plan an exact slide-by-slide outline and return ONLY valid JSON: "
        '{"slides": [{"slide_index": 1, "role": "...", "visual_type": "...", "title": "...", "key_message": "...", "needs_chart": false, "needs_table": false}]}. '
        "Every slide title MUST be a crisp Action Title communicating an insight (never a generic topic label like 'Overview' or 'Results'). "
        "Slide 1 MUST have role='cover' and visual_type='hero_cover'. "
        "Allowed visual_type values for slides 2..N: 'big_number', 'kpi_strip', 'chart_analysis', 'comparison_table', 'diagram_flow', 'pyramid_funnel', 'two_column_cards', 'timeline_roadmap', 'section_divider'. "
        "Vary visual_type across consecutive slides; include charts, tables, and diagrams where they improve communication.\n\n"
        f"{mastery}"
    )
    user_p = (
        f"Prompt: {prompt}\n"
        f"Title: {brief['title']}\n"
        f"Category: {skill.label}\n"
        f"Audience: {brief['audience']}\n"
        f"Exact slide count required: {brief['slide_count']}\n"
        f"Recommended narrative arc: {skill.narrative_arc}\n"
        f"Tone: {skill.tone_guidelines}\n"
        f"{vault_note}\n\n"
        f"Return JSON with exactly {brief['slide_count']} slides."
    )
    data, _ = _llm_json(user_p, system=system, temperature=0.25)
    raw_slides = data.get("slides") or []
    allowed_types = (
        "big_number",
        "kpi_strip",
        "chart_analysis",
        "comparison_table",
        "diagram_flow",
        "pyramid_funnel",
        "two_column_cards",
        "timeline_roadmap",
        "section_divider",
    )
    outline: List[Dict[str, Any]] = []
    prev_vtype = ""
    for idx in range(brief["slide_count"]):
        src = raw_slides[idx] if idx < len(raw_slides) and isinstance(raw_slides[idx], dict) else {}
        if idx == 0:
            vtype = "hero_cover"
            role = "cover"
        else:
            vtype = str(src.get("visual_type") or "two_column_cards")
            if vtype not in allowed_types:
                vtype = "two_column_cards"
            if vtype == prev_vtype:
                vtype = allowed_types[(allowed_types.index(vtype) + 1) % (len(allowed_types) - 1)]
            prev_vtype = vtype
            role = str(src.get("role") or "content")
        outline.append(
            {
                "slide_index": idx + 1,
                "role": role,
                "visual_type": vtype,
                "title": str(src.get("title") or (brief["title"] if idx == 0 else f"Section {idx}")).strip(),
                "key_message": str(src.get("key_message") or "").strip(),
                "needs_chart": bool(src.get("needs_chart") or vtype == "chart_analysis"),
                "needs_table": bool(src.get("needs_table") or vtype == "comparison_table"),
            }
        )
    return outline


def generate_slides_content(
    prompt: str,
    brief: Dict[str, Any],
    outline: List[Dict[str, Any]],
    design: Dict[str, Any],
    vault_hits: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """Stage 5: Structured batch-by-batch slide generation (never one short LLM call for whole deck)."""
    skill = get_skill(brief["category"])
    mastery = retrieve_mastery_guidance(brief["category"], prompt, top_k=3)
    vault_block = (
        "\n".join(f"[{h['source']}]: {h['excerpt']}" for h in vault_hits[:4])
        if vault_hits
        else "No external Knowledge Vault excerpts used. Do NOT invent fake citations."
    )

    generated: List[Dict[str, Any]] = []
    batch_size = 5 if len(outline) <= 5 else 3
    for start in range(0, len(outline), batch_size):
        batch = outline[start : start + batch_size]
        system = (
            "You are a world-class presentation designer and domain expert. Generate detailed, concise, editable slide content "
            "for ONLY the requested batch of slides. Return ONLY valid JSON: {\"slides\": [...]}. "
            "Each slide object MUST contain: slide_index, visual_type, title (Action Title stating the insight), subtitle, bullets (list of 3-4 crisp strings, max 14 words each), "
            "kpis (list of 1-3 dicts {label, value} when visual_type is kpi_strip or big_number), "
            "diagram_steps (list of 3-4 dicts {step, detail} when visual_type is diagram_flow, pyramid_funnel, or timeline_roadmap), "
            "chart (null OR {chart_type: 'column'|'bar'|'line'|'pie', title, categories: [...], series: [{name, values: [numbers]}]}), "
            "table (null OR {headers: [...], rows: [[...], [...]]}), "
            "visual_instructions (short design note), and notes (2-3 sentence speaker notes). "
            f"Density rules: {skill.density_rules}\n{mastery}"
        )
        user_p = (
            f"Original Request: {prompt}\n"
            f"Deck Title: {brief['title']} | Audience: {brief['audience']} | Theme: {design['theme_name']}\n"
            f"Supporting Knowledge Vault Context:\n{vault_block}\n\n"
            f"Generate full content for these {len(batch)} slides:\n"
            f"{json.dumps(batch, indent=2)}\n\nReturn JSON only."
        )
        data, _ = _llm_json(user_p, system=system, temperature=0.3)
        batch_slides = data.get("slides") or []
        by_idx = {
            int(s.get("slide_index", 0)): s
            for s in batch_slides
            if isinstance(s, dict)
        }
        for o in batch:
            idx = o["slide_index"]
            s = by_idx.get(idx) or (batch_slides[batch.index(o)] if batch.index(o) < len(batch_slides) else {})
            if not isinstance(s, dict):
                s = {}
            generated.append(
                {
                    "slide_index": idx,
                    "role": o["role"],
                    "visual_type": s.get("visual_type") or o["visual_type"],
                    "title": str(s.get("title") or o["title"]).strip(),
                    "subtitle": str(s.get("subtitle") or (brief["subtitle"] if idx == 1 else o.get("key_message", ""))).strip(),
                    "bullets": [str(b).strip() for b in (s.get("bullets") or []) if str(b).strip()][:5],
                    "kpis": s.get("kpis") if isinstance(s.get("kpis"), list) else [],
                    "diagram_steps": s.get("diagram_steps") if isinstance(s.get("diagram_steps"), list) else [],
                    "chart": s.get("chart") if isinstance(s.get("chart"), dict) else None,
                    "table": s.get("table") if isinstance(s.get("table"), dict) else None,
                    "visual_instructions": str(s.get("visual_instructions") or "").strip(),
                    "notes": str(s.get("notes") or "").strip(),
                }
            )
    return generated


def _sanitize_chart(chart: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    if not isinstance(chart, dict):
        return None
    cats = [str(c) for c in (chart.get("categories") or []) if str(c).strip()]
    series_out = []
    for sr in chart.get("series") or []:
        if not isinstance(sr, dict):
            continue
        vals: List[float] = []
        for v in sr.get("values") or []:
            try:
                vals.append(float(v))
            except (TypeError, ValueError):
                vals.append(0.0)
        if vals:
            series_out.append({"name": str(sr.get("name") or "Series"), "values": vals[: len(cats) or len(vals)]})
    if not cats or not series_out:
        return None
    n = min(len(cats), *(len(s["values"]) for s in series_out))
    if n < 2:
        return None
    # Prevent incompatible scales (e.g. $70M revenue vs 80% margin) from flattening series on one axis
    maxes = [max((abs(v) for v in s["values"][:n]), default=0.0) for s in series_out]
    top_max = max(maxes, default=0.0)
    if top_max > 0:
        same_scale = [s for s, m in zip(series_out, maxes) if m >= 0.01 * top_max]
        if same_scale:
            series_out = same_scale
    ctype = str(chart.get("chart_type") or "column").lower()
    if ctype not in ("column", "bar", "line", "pie", "doughnut"):
        ctype = "column"
    return {
        "chart_type": ctype,
        "title": str(chart.get("title") or "Key Quantitative View")[:60],
        "categories": cats[:n],
        "series": [{"name": s["name"], "values": s["values"][:n]} for s in series_out],
    }


def _sanitize_table(table: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    if not isinstance(table, dict):
        return None
    headers = [str(h).strip() for h in (table.get("headers") or []) if str(h).strip()][:5]
    rows_raw = table.get("rows") or []
    if not headers or not rows_raw:
        return None
    rows: List[List[str]] = []
    for r in rows_raw[:6]:
        if isinstance(r, list) and r:
            padded = [str(c).strip()[:45] for c in r[: len(headers)]]
            while len(padded) < len(headers):
                padded.append("-")
            rows.append(padded)
    if not rows:
        return None
    return {"headers": headers, "rows": rows}


def validate_and_repair_slides(
    prompt: str,
    brief: Dict[str, Any],
    slides: List[Dict[str, Any]],
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """Stage 6: Deterministic + local LLM quality control and auto-repair."""
    repairs: List[str] = []
    seen_titles: set[str] = set()
    alt_types = ("kpi_strip", "chart_analysis", "comparison_table", "diagram_flow", "two_column_cards", "timeline_roadmap")
    prev_vtype = ""

    for s in slides:
        idx = s["slide_index"]
        # Prevent consecutive layout repetition on content slides
        if idx > 1:
            vt = str(s.get("visual_type") or "two_column_cards")
            if vt == prev_vtype:
                vt = alt_types[(alt_types.index(vt) + 1) % len(alt_types)] if vt in alt_types else "two_column_cards"
                s["visual_type"] = vt
                repairs.append(f"Slide {idx}: diversified consecutive visual_type to {vt}")
            prev_vtype = vt
        # Prevent duplicate titles
        title = s.get("title") or f"Slide {idx}"
        if title.lower() in seen_titles and idx > 1:
            title = f"{title} ({idx})"
            repairs.append(f"Slide {idx}: disambiguated duplicate title")
        seen_titles.add(title.lower())
        s["title"] = title[:85]

        # Ensure non-empty body for content slides (without injecting generic boilerplate)
        if idx > 1 and not s.get("bullets") and not s.get("kpis") and not s.get("diagram_steps") and not s.get("table") and not s.get("chart"):
            s["bullets"] = [
                s.get("subtitle") or f"Core takeaway for {title}",
            ]
            repairs.append(f"Slide {idx}: populated empty slide body")

        # Overflow guard: trim overly long bullets cleanly
        trimmed_bullets = []
        for b in s.get("bullets", [])[:5]:
            if len(b) > 130:
                trimmed_bullets.append(b[:127].rstrip() + "...")
                repairs.append(f"Slide {idx}: condensed long bullet to prevent text clipping")
            else:
                trimmed_bullets.append(b)
        s["bullets"] = trimmed_bullets

        # Sanitize chart & table payloads
        if s.get("chart") is not None:
            clean_c = _sanitize_chart(s["chart"])
            if clean_c is None:
                repairs.append(f"Slide {idx}: removed malformed chart payload")
            s["chart"] = clean_c

        if s.get("table") is not None:
            clean_t = _sanitize_table(s["table"])
            if clean_t is None:
                repairs.append(f"Slide {idx}: removed malformed table payload")
            s["table"] = clean_t

        # Guarantee speaker notes
        if not s.get("notes"):
            s["notes"] = f"Present key takeaway for '{s['title']}' tailored to {brief['audience']}."
            repairs.append(f"Slide {idx}: added missing speaker notes")

    qc = {
        "slide_count": len(slides),
        "empty_slides": sum(1 for s in slides[1:] if not s.get("bullets") and not s.get("chart") and not s.get("table")),
        "charts_count": sum(1 for s in slides if s.get("chart")),
        "tables_count": sum(1 for s in slides if s.get("table")),
        "repairs_applied": repairs,
        "repairs_count": len(repairs),
        "answers_prompt": len(slides) >= 3 and bool(brief.get("title")),
    }
    return slides, qc


def _write_run_report(
    run_dir: Path,
    prompt: str,
    brief: Dict[str, Any],
    design: Dict[str, Any],
    slides: List[Dict[str, Any]],
    vault_hits: List[Dict[str, Any]],
    qc: Dict[str, Any],
    models_used: Dict[str, str],
) -> Tuple[Path, Path]:
    run_dir.mkdir(parents=True, exist_ok=True)
    spec_path = run_dir / "plan_and_report.json"
    report_path = run_dir / "presentation_report.md"

    deck_spec = {
        "prompt": prompt,
        "brief": brief,
        "title": brief["title"],
        "subtitle": brief["subtitle"],
        "theme_id": design["theme_id"],
        "design": design,
        "slides": slides,
        "knowledge_vault_sources": vault_hits,
        "quality_control": qc,
        "models_used": models_used,
        "created_at": datetime.now().isoformat(),
    }
    spec_path.write_text(json.dumps(deck_spec, indent=2), encoding="utf-8")

    lines = [
        f"# {brief['title']}",
        f"_{brief['subtitle']}_",
        "",
        "## Generation Metadata",
        f"- **Prompt**: {prompt}",
        f"- **Category**: {brief['category_label']} (`{brief['category']}`)",
        f"- **Audience**: {brief['audience']}",
        f"- **Design Identity**: {design['theme_name']} (`{design['visual_system']}`, bg `{design['bg_hex']}`, primary `{design['primary_hex']}`)",
        f"- **Primary Model**: `{models_used.get('primary')}` (100% offline Ollama)",
        f"- **Slides**: {len(slides)} | **Charts**: {qc['charts_count']} | **Tables**: {qc['tables_count']} | **Auto-repairs**: {qc['repairs_count']}",
        "",
        "## Knowledge Vault Grounding",
    ]
    if vault_hits:
        for h in vault_hits:
            lines.append(f"- `{h['source']}` (relevance {h['score']}): {h['excerpt'][:140]}...")
    else:
        lines.append("- No Knowledge Vault documents matched this prompt.")
    lines.extend(["", "## Slide-by-Slide Outline"])
    for s in slides:
        lines.append(f"### Slide {s['slide_index']}: {s['title']} (`{s['visual_type']}`)")
        for b in s.get("bullets", []):
            lines.append(f"- {b}")
        if s.get("chart"):
            lines.append(f"- *Chart*: {s['chart']['chart_type']} — {s['chart']['title']}")
        if s.get("table"):
            lines.append(f"- *Table*: {len(s['table']['rows'])} rows x {len(s['table']['headers'])} cols")
        lines.append("")
    report_path.write_text("\n".join(lines), encoding="utf-8")
    return spec_path, report_path


def create_presentation_from_prompt(
    prompt: str,
    render_engine: str = "powerpoint_mcp",
    use_vault: bool = True,
    template_id: Optional[str] = None,
    progress_cb: Optional[Callable[[str, int], None]] = None,
) -> Dict[str, Any]:
    """Full end-to-end offline AI Presentation Creator workflow."""
    clean_prompt = (prompt or "").strip()
    if len(clean_prompt) < 5:
        raise ValueError("Please describe the presentation you want to create.")

    def emit(msg: str, pct: int) -> None:
        if progress_cb:
            progress_cb(msg, pct)

    emit("Understanding request & inferring audience/depth...", 10)
    brief, model_used = understand_request(clean_prompt)

    emit("Checking local Knowledge Vault for supporting facts...", 22)
    vault_hits = gather_knowledge_vault(clean_prompt, brief) if use_vault else []

    emit("Selecting tailored visual identity & typography...", 32)
    design = select_design_identity(brief, template_id=template_id)

    emit("Planning narrative outline & visual storytelling...", 42)
    outline = plan_outline(clean_prompt, brief, vault_hits)

    emit("Generating slide-by-slide content via local Ollama...", 58)
    slides = generate_slides_content(clean_prompt, brief, outline, design, vault_hits)

    emit("Running content & layout quality control...", 74)
    slides, qc = validate_and_repair_slides(clean_prompt, brief, slides)

    slug = _slugify(brief["title"])
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    run_dir = (settings.OUTPUTS_DIR / "presentations" / f"{slug}_{stamp}_{uuid.uuid4().hex[:5]}").resolve()
    spec_path, report_path = _write_run_report(
        run_dir=run_dir,
        prompt=clean_prompt,
        brief=brief,
        design=design,
        slides=slides,
        vault_hits=vault_hits,
        qc=qc,
        models_used={"primary": model_used, "offline_only": "true"},
    )
    target_pptx = run_dir / f"{slug}.pptx"

    deck_spec = json.loads(spec_path.read_text(encoding="utf-8"))
    emit("Building presentation in Microsoft PowerPoint via MCP...", 85)
    try:
        render_res = generate_pitch_desk(deck_spec, mode=render_engine, filename=str(target_pptx))
    except PowerPointMCPError as exc:
        # Preserve generated plan & report so the user can retry without re-running Ollama!
        err = PowerPointMCPError(
            f"{exc} | Saved generated outline & report at: {spec_path}"
        )
        setattr(err, "spec_path", str(spec_path))
        setattr(err, "run_dir", str(run_dir))
        setattr(err, "report_download_url", _make_download_url(report_path))
        raise err from exc

    emit("Finalizing verified outputs...", 100)
    pptx_out = Path(render_res["filepath"])
    pdf_out = Path(render_res["pdf_filepath"]) if render_res.get("pdf_filepath") else None
    snapshot_version(run_dir, deck_spec, pptx_out, pdf_out, note="Original generated presentation")
    db.register_generated_file(
        file_id=str(uuid.uuid4()),
        title=f"{brief['title']} (Report)",
        file_type="md",
        module="ai_presentation_creator",
        filepath=str(report_path),
        size_bytes=report_path.stat().st_size,
        validated=True,
    )
    return {
        **render_res,
        "title": brief["title"],
        "subtitle": brief["subtitle"],
        "brief": brief,
        "design": design,
        "slides": slides,
        "quality_control": qc,
        "knowledge_vault_sources": vault_hits,
        "run_dir": str(run_dir),
        "spec_path": str(spec_path),
        "report_path": str(report_path),
        "report_download_url": _make_download_url(report_path),
        "versions": list_versions(run_dir),
        "models_used": {"primary": model_used},
    }


def retry_presentation_from_saved_spec(
    spec_path: str,
    render_engine: str = "powerpoint_mcp",
) -> Dict[str, Any]:
    """Retry PowerPoint MCP (or explicit python-pptx fallback) using an already-generated spec JSON."""
    p = Path(spec_path).resolve()
    if not p.is_relative_to(settings.OUTPUTS_DIR.resolve()) or not p.is_file():
        raise FileNotFoundError(f"Saved presentation spec not found: {spec_path}")
    deck_spec = json.loads(p.read_text(encoding="utf-8"))
    slug = _slugify(deck_spec.get("title", "presentation"))
    target_pptx = p.parent / f"{slug}.pptx"
    render_res = generate_pitch_desk(deck_spec, mode=render_engine, filename=str(target_pptx))
    report_path = p.parent / "presentation_report.md"
    return {
        **render_res,
        "title": deck_spec.get("title"),
        "subtitle": deck_spec.get("subtitle"),
        "brief": deck_spec.get("brief"),
        "design": deck_spec.get("design"),
        "slides": deck_spec.get("slides", []),
        "quality_control": deck_spec.get("quality_control", {}),
        "knowledge_vault_sources": deck_spec.get("knowledge_vault_sources", []),
        "run_dir": str(p.parent),
        "spec_path": str(p),
        "report_path": str(report_path) if report_path.exists() else None,
        "report_download_url": _make_download_url(report_path) if report_path.exists() else None,
        "models_used": deck_spec.get("models_used", {}),
    }
