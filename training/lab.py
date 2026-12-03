import json
import random
import subprocess
import sys
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

from core.config import settings
from core.database import db
from core.resource_manager import resource_manager
from inference.ollama_client import ollama_client


DEFAULT_MLX_BASE_MODEL = "mlx-community/Qwen2.5-1.5B-Instruct-4bit"


def prepare_instruction_dataset(
    raw_records: List[Dict[str, str]],
    dataset_name: str = "business_instruct",
    valid_ratio: float = 0.15,
) -> Dict[str, Any]:
    """Clean, deduplicate, and split instruction records into MLX-LM chat JSONL format."""
    ds_dir = settings.DATASETS_DIR / dataset_name
    ds_dir.mkdir(parents=True, exist_ok=True)

    seen_prompts = set()
    cleaned: List[Dict[str, Any]] = []
    for rec in raw_records:
        instr = (rec.get("instruction") or rec.get("prompt") or "").strip()
        resp = (rec.get("output") or rec.get("completion") or rec.get("response") or "").strip()
        if len(instr) < 5 or len(resp) < 5:
            continue
        key = instr.lower()
        if key in seen_prompts:
            continue
        seen_prompts.add(key)
        cleaned.append(
            {
                "messages": [
                    {"role": "system", "content": "You are V Business Intelligence specialist assistant."},
                    {"role": "user", "content": instr},
                    {"role": "assistant", "content": resp},
                ]
            }
        )

    if len(cleaned) < 4:
        raise ValueError("Need at least 4 valid, non-duplicate instruction examples to create train/valid split.")

    random.seed(42)
    random.shuffle(cleaned)
    split_idx = max(1, int(len(cleaned) * (1.0 - valid_ratio)))
    train_data = cleaned[:split_idx]
    valid_data = cleaned[split_idx:] or cleaned[-1:]

    train_path = ds_dir / "train.jsonl"
    valid_path = ds_dir / "valid.jsonl"
    train_path.write_text("\n".join(json.dumps(x) for x in train_data) + "\n", encoding="utf-8")
    valid_path.write_text("\n".join(json.dumps(x) for x in valid_data) + "\n", encoding="utf-8")

    return {
        "dataset_name": dataset_name,
        "dataset_dir": str(ds_dir),
        "total_cleaned": len(cleaned),
        "train_count": len(train_data),
        "valid_count": len(valid_data),
        "train_path": str(train_path),
        "valid_path": str(valid_path),
    }


def create_starter_business_dataset() -> Dict[str, Any]:
    """Create a starter business & NEC instruction dataset in datasets/starter_business/."""
    samples = [
        {"instruction": "How do you calculate LTV:CAC ratio for a SaaS startup?", "output": "LTV = (ARPU * Gross Margin %) / Monthly Churn Rate. CAC = Sales & Marketing Spend / New Customers. Divide LTV by CAC; a ratio >= 3:1 is considered healthy."},
        {"instruction": "What are the 9 blocks of the Business Model Canvas?", "output": "Customer Segments, Value Propositions, Channels, Customer Relationships, Revenue Streams, Key Resources, Key Activities, Key Partnerships, and Cost Structure."},
        {"instruction": "Explain Bottom-Up TAM/SAM/SOM sizing with an example.", "output": "Bottom-Up sizing multiplies reachable target customers by expected conversion rate and Annual Contract Value (ACV), e.g. 500 colleges * 20% conversion * INR 50,000 = INR 50 Lakh SOM."},
        {"instruction": "How should an E-Cell structure sponsorship tiers for an E-Summit?", "output": "Create Title Sponsor (40-50% budget, keynote + branding), Co-Sponsor (20-30%, panel + co-branding), Track Sponsor (10-15%, judging + hiring), and In-Kind Partners (F&B, printing, cloud credits)."},
        {"instruction": "What is the formula for Break-Even Units?", "output": "Break-Even Units = Fixed Costs / Contribution Margin per Unit, where Contribution Margin = Selling Price per Unit - Variable Cost per Unit."},
        {"instruction": "What is the Mom Test in customer discovery?", "output": "Ask about past concrete behavior and workarounds rather than hypothetical opinions ('Would you use this?'), so customers cannot give polite false positives."},
        {"instruction": "Name two non-dilutive Indian government grants for early-stage startups.", "output": "Startup India Seed Fund Scheme (SISFS) offering up to INR 20L grant for PoC, and DST NIDHI-PRAYAS offering up to INR 10L for hardware/tech prototypes via TBIs."},
        {"instruction": "What is a healthy CAC payback period?", "output": "For B2B and SaaS startups, a CAC payback period of 12 months or less is generally considered healthy and capital-efficient."},
        {"instruction": "How do you apply Porter's Five Forces to a new startup?", "output": "Assess Threat of New Entrants, Bargaining Power of Buyers, Bargaining Power of Suppliers, Threat of Substitutes, and Industry Rivalry to evaluate structural profitability."},
        {"instruction": "What should be in a 72-hour post-event sponsor impact report?", "output": "Total attendee footfall, social media impressions, event photos, lead/opt-in metrics, and feedback summary to secure renewal for the next edition."},
    ]
    return prepare_instruction_dataset(samples, dataset_name="starter_business")


def run_lora_training(
    dataset_name: str = "starter_business",
    base_model: str = DEFAULT_MLX_BASE_MODEL,
    iters: int = 20,
    batch_size: int = 1,
    lora_layers: int = 4,
    learning_rate: float = 1e-4,
) -> Dict[str, Any]:
    """Run memory-safe MLX-LM LoRA fine-tuning after unloading Ollama models."""
    ds_dir = settings.DATASETS_DIR / dataset_name
    if not (ds_dir / "train.jsonl").exists():
        raise FileNotFoundError(f"Dataset '{dataset_name}' not prepared in {ds_dir}")

    acquired, msg = resource_manager.acquire_workload("mlx_training")
    if not acquired:
        raise RuntimeError(msg)

    try:
        # Unload all Ollama models first to free 16GB unified memory
        ollama_client.unload_all_models()
        ok, res_msg = resource_manager.check_can_run(required_free_gb=2.5)
        if not ok:
            raise RuntimeError(f"Insufficient memory for MLX training: {res_msg}")

        run_id = uuid.uuid4().hex[:8]
        adapter_dir = settings.MODELS_DIR / "mlx" / f"adapter_{dataset_name}_{run_id}"
        adapter_dir.mkdir(parents=True, exist_ok=True)

        cfg = {
            "base_model": base_model,
            "dataset_name": dataset_name,
            "iters": iters,
            "batch_size": batch_size,
            "lora_layers": lora_layers,
            "learning_rate": learning_rate,
            "max_seq_length": 512,
        }

        cmd = [
            sys.executable, "-m", "mlx_lm.lora",
            "--model", base_model,
            "--train",
            "--data", str(ds_dir),
            "--adapter-path", str(adapter_dir),
            "--iters", str(iters),
            "--batch-size", str(batch_size),
            "--num-layers", str(lora_layers),
            "--learning-rate", str(learning_rate),
            "--max-seq-length", "512",
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
        status = "completed" if proc.returncode == 0 else "failed"
        metrics = {
            "returncode": proc.returncode,
            "stdout_tail": proc.stdout[-1200:],
            "stderr_tail": proc.stderr[-800:],
        }
        db.save_training_run(
            run_id=run_id,
            base_model=base_model,
            dataset_path=str(ds_dir),
            adapter_dir=str(adapter_dir),
            status=status,
            config=cfg,
            metrics=metrics,
        )
        return {"run_id": run_id, "status": status, "adapter_dir": str(adapter_dir), "metrics": metrics}
    finally:
        resource_manager.release_workload()


def list_adapters() -> List[Dict[str, Any]]:
    mlx_dir = settings.MODELS_DIR / "mlx"
    if not mlx_dir.exists():
        return []
    adapters = []
    for p in sorted(mlx_dir.iterdir()):
        if p.is_dir() and p.name.startswith("adapter_"):
            files = [f.name for f in p.iterdir()]
            adapters.append({"name": p.name, "path": str(p), "files": files})
    return adapters
