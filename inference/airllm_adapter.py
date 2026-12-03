"""Optional experimental AirLLM adapter isolated via dedicated .venv_airllm."""
import json
import os
import platform
import subprocess
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from core.config import settings
from core.resource_manager import resource_manager
from inference.base import InferenceBackend


# Official AirLLM macOS restriction (airllm/auto_model.py):
# On macOS, AirLLM routes exclusively through AirLLMLlamaMlx.
AIRLLM_MACOS_SUPPORTED_ARCHS = {"LlamaForCausalLM", "MistralForCausalLM"}
UNSUPPORTED_MACOS_HINTS = ("qwen", "chatglm", "baichuan", "internlm", "kimi", "deepseek", "gemma", "phi")


class AirLLMError(RuntimeError):
    """Raised when AirLLM is unavailable, incompatible, or fails inference."""


class AirLLMAdapter(InferenceBackend):
    """Isolated subprocess adapter for AirLLM (never modifies VBI's main .venv)."""

    name = "airllm"

    def __init__(self, venv_python: Optional[Path] = None) -> None:
        self.venv_python = venv_python or (settings.BASE_DIR / ".venv_airllm" / "bin" / "python")

    def is_available(self) -> bool:
        if not self.venv_python.exists():
            return False
        try:
            proc = subprocess.run(
                [str(self.venv_python), "-c", "import airllm; print('ok')"],
                capture_output=True,
                text=True,
                timeout=15,
            )
            return proc.returncode == 0 and "ok" in proc.stdout
        except Exception:
            return False

    def check_model_compatibility(self, model: str) -> tuple[bool, str]:
        if not model or not model.strip():
            return False, "No AirLLM model path or identifier provided."

        model_path = Path(model).expanduser()
        is_mac = platform.system() == "Darwin"

        # 1. Offline mode guard: do not allow remote HF downloads when offline
        if settings.OFFLINE_MODE and not settings.ALLOW_EXTERNAL_NETWORK and not model_path.exists():
            return (
                False,
                f"Offline mode active: local AirLLM model directory not found at '{model}'. "
                "Automatic HuggingFace downloads are disabled.",
            )

        # 2. Inspect config.json if local path exists
        if model_path.exists() and (model_path / "config.json").exists():
            try:
                cfg = json.loads((model_path / "config.json").read_text(encoding="utf-8"))
                archs = cfg.get("architectures") or []
                arch = archs[0] if archs else ""
                if is_mac and arch and arch not in AIRLLM_MACOS_SUPPORTED_ARCHS:
                    return (
                        False,
                        f"Architecture '{arch}' is not supported by AirLLM on macOS. "
                        f"AirLLM's MLX macOS backend only supports: {', '.join(sorted(AIRLLM_MACOS_SUPPORTED_ARCHS))}.",
                    )
            except Exception as exc:
                return False, f"Failed to read model config.json: {exc}"
        elif is_mac:
            lowered = model.lower()
            if any(hint in lowered for hint in UNSUPPORTED_MACOS_HINTS):
                return (
                    False,
                    f"Model '{model}' appears to use an unsupported architecture on macOS. "
                    f"AirLLM on macOS only supports {', '.join(sorted(AIRLLM_MACOS_SUPPORTED_ARCHS))}.",
                )

        # 3. Resource & disk guard
        ok, msg = resource_manager.check_can_run(required_free_gb=1.5)
        if not ok:
            return False, f"Insufficient system resources for AirLLM: {msg}"

        return True, "Compatible"

    def generate(
        self,
        prompt: str,
        model: Optional[str] = None,
        system: Optional[str] = None,
        num_ctx: Optional[int] = None,
        temperature: float = 0.3,
        **kwargs: Any,
    ) -> Dict[str, Any]:
        if not self.is_available():
            raise AirLLMError("AirLLM isolated environment (.venv_airllm) is not installed or unavailable.")
        if not model:
            raise AirLLMError("AirLLM requires an explicit local Llama/Mistral model path.")

        compat, reason = self.check_model_compatibility(model)
        if not compat:
            raise AirLLMError(reason)

        full_prompt = f"{system}\n\n{prompt}" if system else prompt
        max_new_tokens = int(kwargs.get("max_new_tokens", 128))
        ram_before = resource_manager.get_system_stats()["ram_used_gb"]
        t0 = time.perf_counter()

        runner_code = (
            "import json, sys\n"
            "from airllm import AutoModel\n"
            "req = json.loads(sys.stdin.read())\n"
            "m = AutoModel.from_pretrained(req['model'])\n"
            "toks = m.tokenizer([req['prompt']], return_tensors='pt', return_attention_mask=False, truncation=True, max_length=req['max_len'])\n"
            "out = m.generate(toks['input_ids'], max_new_tokens=req['max_new'], use_cache=True, return_dict_in_generate=True)\n"
            "txt = m.tokenizer.decode(out.sequences[0], skip_special_tokens=True)\n"
            "print(json.dumps({'text': txt}))\n"
        )
        env = os.environ.copy()
        if settings.OFFLINE_MODE and not settings.ALLOW_EXTERNAL_NETWORK:
            env["HF_HUB_OFFLINE"] = "1"
            env["TRANSFORMERS_OFFLINE"] = "1"

        payload = json.dumps({
            "model": model,
            "prompt": full_prompt,
            "max_len": min(num_ctx or 512, 2048),
            "max_new": max_new_tokens,
        })
        proc = subprocess.run(
            [str(self.venv_python), "-c", runner_code],
            input=payload,
            capture_output=True,
            text=True,
            env=env,
            timeout=300,
        )
        if proc.returncode != 0:
            raise AirLLMError(f"AirLLM subprocess failed: {proc.stderr[-600:] or proc.stdout[-400:]}")

        data = json.loads(proc.stdout.strip().splitlines()[-1])
        elapsed = round(time.perf_counter() - t0, 2)
        ram_after = resource_manager.get_system_stats()["ram_used_gb"]
        return {
            "backend": "airllm",
            "model": model,
            "response": data.get("text", ""),
            "wall_time_sec": elapsed,
            "ram_before_gb": ram_before,
            "ram_after_gb": ram_after,
        }

    def list_local_models(self) -> List[Dict[str, Any]]:
        """List locally downloaded AirLLM model directories under models/airllm/."""
        airllm_dir = settings.MODELS_DIR / "airllm"
        if not airllm_dir.exists():
            return []
        out: List[Dict[str, Any]] = []
        for p in sorted(airllm_dir.iterdir()):
            if p.is_dir():
                size_bytes = sum(f.stat().st_size for f in p.rglob("*") if f.is_file())
                out.append({
                    "name": p.name,
                    "path": str(p),
                    "size_gb": round(size_bytes / (1024 ** 3), 2),
                    "has_config": (p / "config.json").exists(),
                })
        return out

    def download_model(self, repo_id: str) -> Dict[str, Any]:
        """Download a HuggingFace model into models/airllm/ using .venv_airllm."""
        if not self.is_available():
            raise AirLLMError("AirLLM environment (.venv_airllm) is not installed.")
        clean_id = repo_id.strip()
        if not clean_id or "/" not in clean_id:
            raise AirLLMError("Provide a valid HuggingFace repo ID like 'mistralai/Mistral-7B-Instruct-v0.3'.")
        ok, msg = resource_manager.check_can_run(required_free_gb=1.0)
        if not ok:
            raise AirLLMError(f"Resource check failed: {msg}")

        target_dir = settings.MODELS_DIR / "airllm" / clean_id.replace("/", "--")
        target_dir.mkdir(parents=True, exist_ok=True)
        dl_code = (
            "import sys\n"
            "from huggingface_hub import snapshot_download\n"
            "repo_id, local_dir = sys.argv[1], sys.argv[2]\n"
            "path = snapshot_download(repo_id=repo_id, local_dir=local_dir)\n"
            "print(path)\n"
        )
        env = os.environ.copy()
        env.pop("HF_HUB_OFFLINE", None)
        env.pop("TRANSFORMERS_OFFLINE", None)
        proc = subprocess.run(
            [str(self.venv_python), "-c", dl_code, clean_id, str(target_dir)],
            capture_output=True,
            text=True,
            env=env,
            timeout=1800,
        )
        if proc.returncode != 0:
            raise AirLLMError(f"Download failed: {proc.stderr[-600:] or proc.stdout[-400:]}")
        return {"status": "downloaded", "repo_id": clean_id, "local_path": str(target_dir)}

    def chat(
        self,
        messages: List[Dict[str, str]],
        model: Optional[str] = None,
        num_ctx: Optional[int] = None,
        temperature: float = 0.3,
        **kwargs: Any,
    ) -> Dict[str, Any]:
        prompt = "\n".join(f"{m['role'].upper()}: {m['content']}" for m in messages) + "\nASSISTANT:"
        res = self.generate(prompt=prompt, model=model, num_ctx=num_ctx, temperature=temperature, **kwargs)
        res["message"] = res.get("response", "")
        return res


airllm_adapter = AirLLMAdapter()
