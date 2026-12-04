"""End-to-end LLM + RAG + NEC + Export validation tests (100% local)."""
from pathlib import Path
import time
import pytest

from nec.engine import solve_nec_challenge
from research.engine import run_deep_research
from inference.ollama_client import ollama_client
from core.config import settings
from retrieval.engine import retrieval_engine


@pytest.mark.slow_llm
def test_e2e_research_and_nec_with_local_llm(monkeypatch):
    """Run real local Qwen3:4b research + NEC integration with bounded per-call timeout and timing diagnostics."""
    timings = []
    orig_generate = ollama_client.generate

    def bounded_generate(*args, **kwargs):
        t0 = time.perf_counter()
        kwargs.setdefault("timeout_seconds", 60.0)
        kwargs.setdefault("max_tokens", 700)
        try:
            res = orig_generate(*args, **kwargs)
        except Exception as exc:
            elapsed = round(time.perf_counter() - t0, 2)
            raise AssertionError(
                f"Local Qwen call failed after {elapsed}s (prompt_len={len(kwargs.get('prompt', ''))}, "
                f"model={kwargs.get('model')}): {exc}"
            ) from exc
        timings.append(round(time.perf_counter() - t0, 2))
        return res

    monkeypatch.setattr(ollama_client, "generate", bounded_generate)

    # Ensure knowledge library is indexed
    retrieval_engine.index_directory(settings.KNOWLEDGE_LIBRARY_DIR)

    # 1. Deep Research
    res = run_deep_research(
        question="How should a college E-Cell structure corporate sponsorships and measure sponsor ROI?",
        model="qwen3:4b",
        export_docx=True,
    )
    assert len(res["sub_questions"]) >= 3
    assert len(res["citations"]) > 0
    assert Path(res["output_path"]).exists()

    # 2. NEC Battle Mode
    nec_res = solve_nec_challenge(
        prompt_text="",
        mode="sponsorship_strategist",
        case_id="nec-02",
        duration_minutes=30,
        model="qwen3:4b",
        generate_exports=True,
    )
    assert "problem_analysis" in nec_res["solution"]
    assert len(nec_res["output_files"]) >= 2
    for f in nec_res["output_files"]:
        assert Path(f["filepath"]).exists()
        assert Path(f["filepath"]).stat().st_size > 0

    # 3. Model Unload
    ollama_client.unload_all_models()
    assert len(ollama_client.get_running_models()) == 0
    assert len(timings) >= 2
