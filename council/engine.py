"""Multi-LLM Council engine supporting local Ollama models, external API providers, and browser-tab synthesis."""
import os
import time
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any, Dict, List, Optional

import httpx

from core.config import settings
from core.database import db
from inference.ollama_client import OllamaOfflineError, ollama_client
from retrieval.engine import retrieval_engine


# Uniform provider catalog (11+ LLMs: local + cloud OpenAI-compatible/native)
PROVIDER_CATALOG: Dict[str, Dict[str, Any]] = {
    "ollama": {"label": "Local Ollama", "type": "local", "default_model": settings.DEFAULT_MODEL},
    "openai": {
        "label": "OpenAI (ChatGPT / GPT)",
        "type": "openai_compat",
        "base_url": "https://api.openai.com/v1",
        "env_key": "OPENAI_API_KEY",
        "default_model": "gpt-4o-mini",
    },
    "gemini": {
        "label": "Google Gemini",
        "type": "gemini",
        "env_key": "GEMINI_API_KEY",
        "default_model": "gemini-2.5-flash",
    },
    "claude": {
        "label": "Anthropic Claude",
        "type": "anthropic",
        "env_key": "ANTHROPIC_API_KEY",
        "default_model": "claude-sonnet-4-20250514",
    },
    "deepseek": {
        "label": "DeepSeek",
        "type": "openai_compat",
        "base_url": "https://api.deepseek.com/v1",
        "env_key": "DEEPSEEK_API_KEY",
        "default_model": "deepseek-chat",
    },
    "qwen": {
        "label": "Qwen (DashScope)",
        "type": "openai_compat",
        "base_url": "https://dashscope-intl.aliyuncs.com/compatible-mode/v1",
        "env_key": "DASHSCOPE_API_KEY",
        "default_model": "qwen-plus",
    },
    "perplexity": {
        "label": "Perplexity (Sonar)",
        "type": "openai_compat",
        "base_url": "https://api.perplexity.ai",
        "env_key": "PERPLEXITY_API_KEY",
        "default_model": "sonar",
    },
    "grok": {
        "label": "xAI Grok",
        "type": "openai_compat",
        "base_url": "https://api.x.ai/v1",
        "env_key": "XAI_API_KEY",
        "default_model": "grok-3-mini",
    },
    "mistral": {
        "label": "Mistral AI",
        "type": "openai_compat",
        "base_url": "https://api.mistral.ai/v1",
        "env_key": "MISTRAL_API_KEY",
        "default_model": "mistral-small-latest",
    },
    "kimi": {
        "label": "Moonshot Kimi",
        "type": "openai_compat",
        "base_url": "https://api.moonshot.cn/v1",
        "env_key": "MOONSHOT_API_KEY",
        "default_model": "moonshot-v1-8k",
    },
    "openrouter": {
        "label": "OpenRouter (Multi-Model)",
        "type": "openai_compat",
        "base_url": "https://openrouter.ai/api/v1",
        "env_key": "OPENROUTER_API_KEY",
        "default_model": "meta-llama/llama-3.3-70b-instruct:free",
    },
    "groq": {
        "label": "Groq",
        "type": "openai_compat",
        "base_url": "https://api.groq.com/openai/v1",
        "env_key": "GROQ_API_KEY",
        "default_model": "llama-3.3-70b-versatile",
    },
}


def get_provider_status() -> List[Dict[str, Any]]:
    """Return all 12 supported providers with local/API readiness."""
    saved_keys: Dict[str, str] = db.get_setting("council_api_keys", {}) or {}
    ollama_models = [m.get("name") for m in ollama_client.list_models()] if ollama_client.is_healthy() else []
    out: List[Dict[str, Any]] = []
    for pid, meta in PROVIDER_CATALOG.items():
        if pid == "ollama":
            out.append({
                "id": pid,
                "label": meta["label"],
                "type": "local",
                "configured": len(ollama_models) > 0,
                "models": ollama_models,
                "default_model": ollama_models[0] if ollama_models else meta["default_model"],
            })
        else:
            env_name = meta.get("env_key", "")
            has_key = bool(saved_keys.get(pid) or os.environ.get(env_name))
            out.append({
                "id": pid,
                "label": meta["label"],
                "type": meta["type"],
                "configured": has_key,
                "env_key": env_name,
                "default_model": meta["default_model"],
            })
    return out


def _call_member(
    provider: str,
    model: Optional[str],
    prompt: str,
    system: str,
    allow_external: bool,
) -> Dict[str, Any]:
    """Invoke a single council member (local Ollama or external API)."""
    t0 = time.perf_counter()
    spec = PROVIDER_CATALOG.get(provider)
    if not spec:
        return {"provider": provider, "model": model, "ok": False, "error": f"Unknown provider '{provider}'"}

    chosen_model = model or spec["default_model"]
    if provider == "ollama":
        try:
            res = ollama_client.generate(prompt=prompt, model=chosen_model, system=system, temperature=0.35)
            return {
                "provider": "ollama",
                "model": res["model"],
                "ok": True,
                "response": res["response"],
                "tokens_per_sec": res["tokens_per_sec"],
                "elapsed_sec": round(time.perf_counter() - t0, 2),
            }
        except OllamaOfflineError as exc:
            return {"provider": "ollama", "model": chosen_model, "ok": False, "error": str(exc)}

    if not allow_external:
        return {
            "provider": provider,
            "model": chosen_model,
            "ok": False,
            "error": "Offline mode active: enable 'Allow External APIs' to query cloud LLMs directly.",
        }

    saved_keys: Dict[str, str] = db.get_setting("council_api_keys", {}) or {}
    api_key = saved_keys.get(provider) or os.environ.get(spec.get("env_key", ""), "")
    if not api_key:
        return {
            "provider": provider,
            "model": chosen_model,
            "ok": False,
            "error": f"Missing API key ({spec.get('env_key')}). Set it in Council Keys or use Browser Tab mode.",
        }

    try:
        with httpx.Client(timeout=60.0) as client:
            if spec["type"] == "openai_compat":
                resp = client.post(
                    f"{spec['base_url']}/chat/completions",
                    headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
                    json={
                        "model": chosen_model,
                        "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}],
                        "temperature": 0.35,
                    },
                )
                resp.raise_for_status()
                txt = resp.json()["choices"][0]["message"]["content"]
            elif spec["type"] == "anthropic":
                resp = client.post(
                    "https://api.anthropic.com/v1/messages",
                    headers={
                        "x-api-key": api_key,
                        "anthropic-version": "2023-06-01",
                        "Content-Type": "application/json",
                    },
                    json={
                        "model": chosen_model,
                        "max_tokens": 1024,
                        "system": system,
                        "messages": [{"role": "user", "content": prompt}],
                    },
                )
                resp.raise_for_status()
                txt = resp.json()["content"][0]["text"]
            elif spec["type"] == "gemini":
                resp = client.post(
                    f"https://generativelanguage.googleapis.com/v1beta/models/{chosen_model}:generateContent?key={api_key}",
                    json={"contents": [{"parts": [{"text": f"{system}\n\n{prompt}"}]}]},
                )
                resp.raise_for_status()
                txt = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
            else:
                return {"provider": provider, "model": chosen_model, "ok": False, "error": "Unsupported provider type"}

        return {
            "provider": provider,
            "model": chosen_model,
            "ok": True,
            "response": txt,
            "elapsed_sec": round(time.perf_counter() - t0, 2),
        }
    except Exception as exc:
        return {"provider": provider, "model": chosen_model, "ok": False, "error": str(exc)}


def run_council(
    topic: str,
    members: List[Dict[str, str]],
    judge_model: Optional[str] = None,
    use_rag: bool = True,
    allow_external: bool = False,
) -> Dict[str, Any]:
    """Serve the exact same prompt ('same tea') to all selected council members and synthesize consensus."""
    context_block = ""
    citations: List[Dict[str, Any]] = []
    if use_rag:
        hits = retrieval_engine.search(topic, top_k=4)
        citations = [{"filename": h["filename"], "page_number": h["page_number"], "score": h["score"]} for h in hits]
        if hits:
            context_block = "\n\n".join(f"[{h['filename']}, p.{h['page_number']}]\n{h['text']}" for h in hits)

    system_prompt = (
        "You are a member of the V Business Intelligence Multi-LLM Council. "
        "Be concise, concrete, and analytical. Cite local sources [filename, p.X] if provided."
    )
    shared_prompt = f"COUNCIL TOPIC:\n{topic}"
    if context_block:
        shared_prompt = f"LOCAL KNOWLEDGE CONTEXT:\n{context_block}\n\n{shared_prompt}"

    # Run external members in parallel; run local Ollama members sequentially to respect unified RAM
    local_members = [m for m in members if m.get("provider") == "ollama"]
    remote_members = [m for m in members if m.get("provider") != "ollama"]
    results: List[Dict[str, Any]] = []

    if remote_members:
        with ThreadPoolExecutor(max_workers=min(6, len(remote_members))) as pool:
            futs = [
                pool.submit(_call_member, m["provider"], m.get("model"), shared_prompt, system_prompt, allow_external)
                for m in remote_members
            ]
            for fut in as_completed(futs):
                results.append(fut.result())

    for m in local_members:
        results.append(_call_member(m["provider"], m.get("model"), shared_prompt, system_prompt, allow_external))

    successful = [r for r in results if r.get("ok")]
    synthesis = ""
    if successful:
        combined = "\n\n---\n\n".join(
            f"[{r['provider']}:{r['model']}]\n{r['response'][:1800]}" for r in successful
        )
        judge_prompt = (
            f"Topic: {topic}\n\nCouncil Member Responses:\n{combined}\n\n"
            "Synthesize the strongest consensus, highlight key disagreements/blindspots, "
            "and produce an actionable final recommendation."
        )
        try:
            jres = ollama_client.generate(
                prompt=judge_prompt,
                model=judge_model,
                system="You are the Council Judge. Synthesize multi-model outputs objectively.",
                temperature=0.2,
            )
            synthesis = jres["response"]
        except Exception as exc:
            synthesis = f"Judge synthesis unavailable ({exc}). Review individual member outputs above."
    else:
        synthesis = "No council members succeeded. Check Ollama status or API keys, or use Browser Tab Synthesis."

    return {
        "council_id": str(uuid.uuid4())[:8],
        "topic": topic,
        "shared_prompt": shared_prompt,
        "citations": citations,
        "members": results,
        "synthesis": synthesis,
    }


def synthesize_browser_responses(
    topic: str,
    responses: List[Dict[str, str]],
    judge_model: Optional[str] = None,
) -> Dict[str, Any]:
    """Synthesize pasted responses from browser-based LLMs (GPT, Gemini, Claude, DeepSeek, etc.)."""
    valid = [r for r in responses if (r.get("text") or "").strip()]
    if not valid:
        raise ValueError("Provide at least one LLM response to synthesize.")

    joined = "\n\n---\n\n".join(f"[{r.get('name', 'LLM')}]\n{r['text'][:2500]}" for r in valid)
    prompt = (
        f"Topic: {topic}\n\nBrowser Council Responses ({len(valid)} models):\n{joined}\n\n"
        "Produce: 1) Consensus Points, 2) Key Disagreements / Unique Insights, 3) Prioritized Action Plan."
    )
    res = ollama_client.generate(
        prompt=prompt,
        model=judge_model,
        system="You are the Lead Council Synthesizer. Merge multi-LLM insights cleanly.",
        temperature=0.2,
    )
    return {
        "topic": topic,
        "models_count": len(valid),
        "judge_model": res["model"],
        "synthesis": res["response"],
        "tokens_per_sec": res["tokens_per_sec"],
    }
