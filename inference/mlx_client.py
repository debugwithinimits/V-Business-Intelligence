"""Native Apple Silicon MLX-LM inference client (primary fast local runner alongside Ollama)."""
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from core.config import settings
from core.resource_manager import resource_manager
from inference.base import InferenceBackend


class MLXInferenceError(RuntimeError):
    """Raised when MLX-LM inference fails or no local MLX model is available."""


class MLXClient(InferenceBackend):
    """Fast native Apple Silicon Metal inference via mlx-lm (4-bit models at 35-60 tok/s)."""

    name = "mlx"

    def __init__(self) -> None:
        self._loaded_model_id: Optional[str] = None
        self._model = None
        self._tokenizer = None

    def is_available(self) -> bool:
        try:
            import mlx.core  # noqa: F401
            import mlx_lm  # noqa: F401
            return True
        except Exception:
            return False

    def list_local_models(self) -> List[Dict[str, Any]]:
        """List locally cached MLX model directories under models/mlx/."""
        mlx_dir = settings.MLX_MODELS_DIR
        if not mlx_dir.exists():
            return []
        out: List[Dict[str, Any]] = []
        for p in sorted(mlx_dir.iterdir()):
            if p.is_dir() and not p.name.startswith("adapter_") and (p / "config.json").exists():
                out.append({"name": p.name, "path": str(p)})
        return out

    def check_model_compatibility(self, model: str) -> tuple[bool, str]:
        if not self.is_available():
            return False, "mlx / mlx-lm not installed."
        p = Path(model).expanduser()
        if settings.OFFLINE_MODE and not settings.ALLOW_EXTERNAL_NETWORK and not p.exists():
            return False, f"Offline mode active: local MLX model directory not found at '{model}'."
        ok, msg = resource_manager.check_can_run(required_free_gb=1.5)
        if not ok:
            return False, msg
        return True, "Compatible"

    def unload(self) -> None:
        self._model = None
        self._tokenizer = None
        self._loaded_model_id = None

    def _ensure_loaded(self, model_path: str) -> None:
        if self._loaded_model_id == model_path and self._model is not None:
            return
        from mlx_lm import load
        self.unload()
        self._model, self._tokenizer = load(model_path)
        self._loaded_model_id = model_path

    def generate(
        self,
        prompt: str,
        model: Optional[str] = None,
        system: Optional[str] = None,
        num_ctx: Optional[int] = None,
        temperature: float = 0.3,
        **kwargs: Any,
    ) -> Dict[str, Any]:
        if not model:
            local = self.list_local_models()
            if not local:
                raise MLXInferenceError("No local MLX model found in models/mlx/.")
            model = local[0]["path"]

        ok, reason = self.check_model_compatibility(model)
        if not ok:
            raise MLXInferenceError(reason)

        from mlx_lm import generate as mlx_generate

        self._ensure_loaded(model)
        full_prompt = f"{system}\n\n{prompt}" if system else prompt
        if hasattr(self._tokenizer, "apply_chat_template"):
            msgs = []
            if system:
                msgs.append({"role": "system", "content": system})
            msgs.append({"role": "user", "content": prompt})
            try:
                full_prompt = self._tokenizer.apply_chat_template(
                    msgs, tokenize=False, add_generation_prompt=True
                )
            except Exception:
                pass

        max_tokens = int(kwargs.get("max_tokens", 512))
        t0 = time.perf_counter()
        text = mlx_generate(
            self._model,
            self._tokenizer,
            prompt=full_prompt,
            max_tokens=max_tokens,
            verbose=False,
        )
        elapsed = round(time.perf_counter() - t0, 2)
        return {
            "backend": "mlx",
            "model": model,
            "response": text,
            "wall_time_sec": elapsed,
            "tokens_per_sec": round(len(text.split()) * 1.3 / max(elapsed, 0.01), 2),
        }

    def chat(
        self,
        messages: List[Dict[str, str]],
        model: Optional[str] = None,
        num_ctx: Optional[int] = None,
        temperature: float = 0.3,
        **kwargs: Any,
    ) -> Dict[str, Any]:
        prompt = "\n".join(f"{m['role'].upper()}: {m['content']}" for m in messages)
        res = self.generate(prompt=prompt, model=model, num_ctx=num_ctx, temperature=temperature, **kwargs)
        res["message"] = res.get("response", "")
        return res


mlx_client = MLXClient()
