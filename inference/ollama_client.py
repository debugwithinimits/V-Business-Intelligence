import time
from typing import Any, Dict, List, Optional

import httpx

from core.config import settings
from core.resource_manager import is_local_url, resource_manager


class OllamaOfflineError(RuntimeError):
    """Raised when Ollama is unreachable or a non-local URL is configured."""


class OllamaClient:
    """Strictly local Ollama client (no cloud fallback, no API keys)."""

    def __init__(self, base_url: Optional[str] = None) -> None:
        self.base_url = (base_url or settings.OLLAMA_BASE_URL).rstrip("/")
        if not is_local_url(self.base_url):
            raise OllamaOfflineError(
                f"Blocked non-local inference URL '{self.base_url}'. Offline mode permits localhost only."
            )

    def is_healthy(self) -> bool:
        try:
            with httpx.Client(timeout=3.0) as client:
                resp = client.get(f"{self.base_url}/api/tags")
                return resp.status_code == 200
        except Exception:
            return False

    def list_models(self) -> List[Dict[str, Any]]:
        try:
            with httpx.Client(timeout=5.0) as client:
                resp = client.get(f"{self.base_url}/api/tags")
                resp.raise_for_status()
                return resp.json().get("models", [])
        except Exception:
            return []

    def get_running_models(self) -> List[Dict[str, Any]]:
        try:
            with httpx.Client(timeout=5.0) as client:
                resp = client.get(f"{self.base_url}/api/ps")
                resp.raise_for_status()
                return resp.json().get("models", [])
        except Exception:
            return []

    def unload_model(self, model: str) -> bool:
        """Unload a model from Ollama unified memory immediately."""
        try:
            with httpx.Client(timeout=15.0) as client:
                resp = client.post(
                    f"{self.base_url}/api/generate",
                    json={"model": model, "prompt": "", "keep_alive": 0},
                )
                return resp.status_code == 200
        except Exception:
            return False

    def unload_all_models(self) -> None:
        for m in self.get_running_models():
            name = m.get("name") or m.get("model")
            if name:
                self.unload_model(name)

    def _ensure_single_model_loaded(self, target_model: str) -> None:
        """Unload any other Ollama model before loading target_model to protect 16 GB unified memory."""
        for m in self.get_running_models():
            name = m.get("name") or m.get("model")
            if name and not name.startswith(target_model):
                self.unload_model(name)

    def _resolve_model(self, requested: Optional[str]) -> str:
        target = requested or settings.DEFAULT_MODEL
        installed = [m.get("name") or m.get("model") for m in self.list_models()]
        installed = [n for n in installed if n]
        if not installed:
            return target
        if any(n == target or n.startswith(f"{target}:") for n in installed):
            return target
        return installed[0]

    def generate(
        self,
        prompt: str,
        model: Optional[str] = None,
        system: Optional[str] = None,
        num_ctx: Optional[int] = None,
        temperature: float = 0.3,
        json_mode: bool = False,
        think: bool = False,
    ) -> Dict[str, Any]:
        target_model = self._resolve_model(model)
        self._ensure_single_model_loaded(target_model)
        ok, msg = resource_manager.check_can_run(required_free_gb=0.5)
        if not ok:
            raise OllamaOfflineError(f"Resource check failed: {msg}")
        ctx = min(num_ctx or settings.DEFAULT_NUM_CTX, settings.MAX_NUM_CTX)

        payload: Dict[str, Any] = {
            "model": target_model,
            "prompt": prompt,
            "stream": False,
            "think": think,
            "options": {
                "num_ctx": ctx,
                "temperature": temperature,
            },
        }
        if system:
            payload["system"] = system
        if json_mode:
            payload["format"] = "json"

        try:
            with httpx.Client(timeout=settings.OLLAMA_TIMEOUT_SECONDS) as client:
                resp = client.post(f"{self.base_url}/api/generate", json=payload)
                if resp.status_code == 500 and json_mode:
                    payload.pop("format", None)
                    resp = client.post(f"{self.base_url}/api/generate", json=payload)
                resp.raise_for_status()
                data = resp.json()
                eval_count = data.get("eval_count", 0)
                eval_ns = data.get("eval_duration", 1)
                tok_per_sec = round(eval_count / (eval_ns / 1e9), 2) if eval_ns else 0.0
                return {
                    "model": target_model,
                    "response": data.get("response", ""),
                    "eval_count": eval_count,
                    "prompt_eval_count": data.get("prompt_eval_count", 0),
                    "tokens_per_sec": tok_per_sec,
                    "total_duration_sec": round(data.get("total_duration", 0) / 1e9, 2),
                }
        except httpx.HTTPError as exc:
            raise OllamaOfflineError(f"Local Ollama inference failed for '{target_model}': {exc}") from exc

    def chat(
        self,
        messages: List[Dict[str, str]],
        model: Optional[str] = None,
        num_ctx: Optional[int] = None,
        temperature: float = 0.3,
        think: bool = False,
    ) -> Dict[str, Any]:
        target_model = self._resolve_model(model)
        self._ensure_single_model_loaded(target_model)
        ok, msg = resource_manager.check_can_run(required_free_gb=0.5)
        if not ok:
            raise OllamaOfflineError(f"Resource check failed: {msg}")
        ctx = min(num_ctx or settings.DEFAULT_NUM_CTX, settings.MAX_NUM_CTX)

        payload = {
            "model": target_model,
            "messages": messages,
            "stream": False,
            "think": think,
            "options": {
                "num_ctx": ctx,
                "temperature": temperature,
            },
        }
        try:
            with httpx.Client(timeout=settings.OLLAMA_TIMEOUT_SECONDS) as client:
                resp = client.post(f"{self.base_url}/api/chat", json=payload)
                resp.raise_for_status()
                data = resp.json()
                eval_count = data.get("eval_count", 0)
                eval_ns = data.get("eval_duration", 1)
                tok_per_sec = round(eval_count / (eval_ns / 1e9), 2) if eval_ns else 0.0
                return {
                    "model": target_model,
                    "message": data.get("message", {}).get("content", ""),
                    "eval_count": eval_count,
                    "tokens_per_sec": tok_per_sec,
                    "total_duration_sec": round(data.get("total_duration", 0) / 1e9, 2),
                }
        except httpx.HTTPError as exc:
            raise OllamaOfflineError(f"Local Ollama chat failed for '{target_model}': {exc}") from exc

    def benchmark_model(self, model: str, num_ctx: int = 8192) -> Dict[str, Any]:
        """Run a standardized business-reasoning benchmark on a local Ollama model."""
        prompt = (
            "In 4 concise bullet points, explain how a B2B SaaS startup should calculate "
            "LTV:CAC ratio and payback period, and what healthy benchmarks look like."
        )
        ram_before = resource_manager.get_system_stats()["ram_used_gb"]
        t0 = time.perf_counter()
        result = self.generate(prompt=prompt, model=model, num_ctx=num_ctx, temperature=0.2)
        elapsed = round(time.perf_counter() - t0, 2)
        ram_after = resource_manager.get_system_stats()["ram_used_gb"]
        return {
            "model": model,
            "num_ctx": num_ctx,
            "tokens_generated": result["eval_count"],
            "tokens_per_sec": result["tokens_per_sec"],
            "wall_time_sec": elapsed,
            "ram_before_gb": ram_before,
            "ram_after_gb": ram_after,
            "sample_output_preview": result["response"][:200],
        }


ollama_client = OllamaClient()
