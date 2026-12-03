"""Inference engine router: Ollama is default; AirLLM is optional with graceful fallback."""
from typing import Any, Dict, List, Optional

from core.config import settings
from inference.airllm_adapter import AirLLMAdapter, AirLLMError, airllm_adapter
from inference.ollama_client import OllamaClient, ollama_client


class InferenceRouter:
    """Selects between Ollama (default) and optional AirLLM with automatic fallback."""

    def __init__(
        self,
        ollama: Optional[OllamaClient] = None,
        airllm: Optional[AirLLMAdapter] = None,
    ) -> None:
        self.ollama = ollama or ollama_client
        self.airllm = airllm or airllm_adapter

    def list_backends(self) -> Dict[str, Any]:
        return {
            "default": "ollama",
            "ollama": {"available": self.ollama.is_healthy(), "default_model": settings.DEFAULT_MODEL},
            "airllm": {
                "available": self.airllm.is_available(),
                "experimental": True,
                "macos_supported_architectures": ["LlamaForCausalLM", "MistralForCausalLM"],
            },
        }

    def generate(
        self,
        prompt: str,
        backend: str = "ollama",
        model: Optional[str] = None,
        fallback_to_ollama: bool = True,
        **kwargs: Any,
    ) -> Dict[str, Any]:
        if backend == "airllm":
            try:
                self.ollama.unload_all_models()
                res = self.airllm.generate(prompt=prompt, model=model, **kwargs)
                res["fallback_used"] = False
                return res
            except (AirLLMError, Exception) as exc:
                if not fallback_to_ollama:
                    raise
                fallback_model = settings.DEFAULT_MODEL
                res = self.ollama.generate(prompt=prompt, model=fallback_model, **kwargs)
                res["backend"] = "ollama"
                res["fallback_used"] = True
                res["fallback_reason"] = str(exc)
                return res

        res = self.ollama.generate(prompt=prompt, model=model, **kwargs)
        res["backend"] = "ollama"
        res["fallback_used"] = False
        return res

    def chat(
        self,
        messages: List[Dict[str, str]],
        backend: str = "ollama",
        model: Optional[str] = None,
        fallback_to_ollama: bool = True,
        **kwargs: Any,
    ) -> Dict[str, Any]:
        if backend == "airllm":
            try:
                self.ollama.unload_all_models()
                res = self.airllm.chat(messages=messages, model=model, **kwargs)
                res["fallback_used"] = False
                return res
            except (AirLLMError, Exception) as exc:
                if not fallback_to_ollama:
                    raise
                fallback_model = settings.DEFAULT_MODEL
                res = self.ollama.chat(messages=messages, model=fallback_model, **kwargs)
                res["backend"] = "ollama"
                res["fallback_used"] = True
                res["fallback_reason"] = str(exc)
                return res

        res = self.ollama.chat(messages=messages, model=model, **kwargs)
        res["backend"] = "ollama"
        res["fallback_used"] = False
        return res


inference_router = InferenceRouter()
