import json
import uuid
from typing import Any, Dict, List, Optional

from core.config import settings
from core.database import db
from inference.ollama_client import ollama_client
from presentations.generator import create_docx
from retrieval.engine import retrieval_engine


def _decompose_question(question: str, model: Optional[str] = None) -> List[str]:
    prompt = (
        "Break down the following business research question into 3 to 4 specific, non-overlapping "
        "sub-questions that can be answered by searching a business knowledge library. "
        "Return ONLY a JSON object with key 'sub_questions' containing a list of strings.\n\n"
        f"Question: {question}"
    )
    try:
        res = ollama_client.generate(prompt=prompt, model=model, temperature=0.2, json_mode=True)
        parsed = json.loads(res["response"])
        subs = parsed.get("sub_questions", [])
        if isinstance(subs, list) and subs:
            return [str(s) for s in subs[:4]]
    except Exception:
        pass
    return [
        question,
        f"Key frameworks, metrics, or unit economics related to: {question}",
        f"Risks, market constraints, and execution steps for: {question}",
    ]


def run_deep_research(
    question: str,
    model: Optional[str] = None,
    top_k_per_query: int = 4,
    export_docx: bool = False,
) -> Dict[str, Any]:
    """Execute multi-step local research strictly grounded in the Knowledge Vault."""
    sub_questions = _decompose_question(question, model=model)
    all_queries = [question] + sub_questions

    seen_chunks: Dict[str, Dict[str, Any]] = {}
    for q in all_queries:
        hits = retrieval_engine.search(q, top_k=top_k_per_query)
        for h in hits:
            cid = h["chunk_id"]
            if cid not in seen_chunks or h["score"] > seen_chunks[cid]["score"]:
                seen_chunks[cid] = h

    evidence = sorted(seen_chunks.values(), key=lambda x: x["score"], reverse=True)[:10]

    if evidence:
        context_blocks = []
        for idx, ev in enumerate(evidence, start=1):
            context_blocks.append(
                f"[Source {idx}: {ev['filename']} | Page {ev['page_number']} | Score {ev['score']}]\n{ev['text']}"
            )
        context_text = "\n\n---\n\n".join(context_blocks)
    else:
        context_text = "NO RELEVANT LOCAL SOURCES FOUND IN KNOWLEDGE VAULT."

    system_prompt = (
        "You are V Business Intelligence Deep Research Analyst operating 100% OFFLINE. "
        "STRICT RULES:\n"
        "1. Use ONLY the provided Local Sources. Never claim to have accessed the internet.\n"
        "2. Cite sources inline as [filename, p.X].\n"
        "3. Clearly separate 'Verified Facts (from Local Sources)' from 'Strategic Assumptions & Inferences'.\n"
        "4. Explicitly list 'Knowledge Gaps' where local sources do not cover the question.\n"
        "5. Never fabricate statistics or official competition rules."
    )

    synthesis_prompt = (
        f"Main Research Question: {question}\n\n"
        f"Sub-Questions Investigated:\n" + "\n".join(f"- {sq}" for sq in sub_questions) + "\n\n"
        f"Local Evidence Retrieved:\n{context_text}\n\n"
        "Produce a structured Markdown report with these exact sections:\n"
        "## 1. Executive Summary\n"
        "## 2. Verified Facts (from Local Sources)\n"
        "## 3. Evidence Comparison & Synthesis\n"
        "## 4. Strategic Assumptions & Inferences\n"
        "## 5. Knowledge Gaps (Not Found Locally)\n"
        "## 6. Actionable Recommendations\n"
        "## 7. Local Source Citations\n"
    )

    gen = ollama_client.generate(
        prompt=synthesis_prompt,
        model=model,
        system=system_prompt,
        num_ctx=settings.DEFAULT_NUM_CTX,
        temperature=0.25,
    )
    report_md = gen["response"]

    citations = [
        {
            "filename": ev["filename"],
            "page_number": ev["page_number"],
            "category": ev["category"],
            "score": ev["score"],
            "excerpt": ev["text"][:180],
        }
        for ev in evidence
    ]

    report_id = str(uuid.uuid4())
    output_path = None
    settings.OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)
    md_path = settings.OUTPUTS_DIR / f"research_{report_id[:8]}.md"
    md_path.write_text(f"# Deep Research Report\n\n**Question:** {question}\n\n{report_md}", encoding="utf-8")
    output_path = str(md_path)

    if export_docx:
        docx_res = create_docx(
            title=f"Research Report: {question[:60]}",
            sections=[
                {"heading": "Research Question", "body": question},
                {"heading": "Sub-Questions", "bullets": sub_questions},
                {"heading": "Findings & Synthesis", "body": report_md},
            ],
            filename=f"research_{report_id[:8]}",
        )
        output_path = docx_res["filepath"]

    db.save_research_report(
        report_id=report_id,
        question=question,
        sub_questions=sub_questions,
        report_md=report_md,
        citations=citations,
        output_path=output_path,
    )

    return {
        "report_id": report_id,
        "question": question,
        "sub_questions": sub_questions,
        "report_markdown": report_md,
        "citations": citations,
        "output_path": output_path,
        "tokens_per_sec": gen["tokens_per_sec"],
    }
