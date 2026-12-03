"""Presentation Coach: speaker notes, full script, slide timings, judge Q&A, weaknesses & rehearsal."""
import json
from typing import Any, Dict, List, Optional

from inference.ollama_client import ollama_client


def generate_coaching_package(
    deck_spec: Dict[str, Any],
    duration_minutes: int = 10,
    audience: str = "Competition Judges & Seed Investors",
    use_llm: bool = True,
    model: Optional[str] = None,
) -> Dict[str, Any]:
    """Generate slide-specific speaker notes, script, timing, judge Q&A, weaknesses, and rehearsal plan."""
    slides = deck_spec.get("slides", [])
    total_slides = len(slides) + 1  # +1 for cover
    total_seconds = max(60, duration_minutes * 60)

    # Allocate time: cover gets 35s, financial/solution slides get slightly more, closing gets 45s
    per_slide_sec = max(25, total_seconds // max(1, total_slides))
    timings: List[Dict[str, Any]] = [
        {"slide": 1, "title": deck_spec.get("title", "Cover"), "seconds": min(45, per_slide_sec), "cue": "Hook the room & state the core thesis."}
    ]
    script_parts: List[str] = [
        f"[Slide 1 — Cover ({min(45, per_slide_sec)}s)]: Good morning. Today we present {deck_spec.get('title', 'our venture')} — {deck_spec.get('subtitle', '')}."
    ]

    for idx, s in enumerate(slides, start=2):
        bullets = [str(b) for b in s.get("bullets", [])]
        note = s.get("notes") or (f"Cover key points: {'; '.join(bullets[:2])}" if bullets else f"Present {s.get('title', '')}.")
        sec = per_slide_sec
        timings.append({"slide": idx, "title": s.get("title", f"Slide {idx}"), "seconds": sec, "cue": note})
        script_parts.append(f"[Slide {idx} — {s.get('title', '')} ({sec}s)]: {note} Key takeaways: {'. '.join(bullets[:3])}.")

    qa_pairs: List[Dict[str, str]] = []
    weaknesses: List[str] = []

    if use_llm:
        summary_txt = "\n".join(f"- {s.get('title')}: {', '.join(str(b) for b in s.get('bullets', [])[:2])}" for s in slides[:10])
        prompt = (
            f"Audience: {audience}\nDeck: {deck_spec.get('title')}\nSlides:\n{summary_txt}\n\n"
            "Return ONLY JSON with:\n"
            "judge_qa: list of 4 objects {question, strong_answer},\n"
            "potential_weaknesses: list of 3 critical weaknesses judges might challenge."
        )
        try:
            res = ollama_client.generate(prompt=prompt, model=model, json_mode=True, temperature=0.3)
            parsed = json.loads(res["response"])
            qa_pairs = parsed.get("judge_qa", [])[:5]
            weaknesses = parsed.get("potential_weaknesses", [])[:4]
        except Exception:
            pass

    if not qa_pairs:
        qa_pairs = [
            {
                "question": "How did you validate customer willingness to pay?",
                "strong_answer": "We rely on problem-discovery interviews (Mom Test) and a concierge/pilot MVP before scaling spend.",
            },
            {
                "question": "What happens to your unit economics if CAC rises by 30%?",
                "strong_answer": "Our Financial Studio scenario model tracks LTV:CAC and payback period; we maintain >= 3:1 LTV:CAC buffer.",
            },
            {
                "question": "What is your defensible moat against larger incumbents?",
                "strong_answer": "Tight beachhead focus, local distribution partnerships, and lower customer acquisition overhead.",
            },
        ]
    if not weaknesses:
        weaknesses = [
            "Assumptions on early conversion rate require live pilot validation.",
            "Working-capital or payback sensitivity if onboarding slows down.",
            "Need explicit primary citations for any macro TAM figures.",
        ]

    return {
        "deck_title": deck_spec.get("title", "Presentation"),
        "target_duration_minutes": duration_minutes,
        "total_slides": total_slides,
        "slide_timings": timings,
        "full_script": "\n\n".join(script_parts),
        "judge_qa": qa_pairs,
        "potential_weaknesses": weaknesses,
        "rehearsal_mode": {
            "total_seconds": sum(t["seconds"] for t in timings),
            "checkpoints": [{"slide": t["slide"], "at_second": sum(x["seconds"] for x in timings[:i+1]), "cue": t["cue"]} for i, t in enumerate(timings)],
        },
    }
