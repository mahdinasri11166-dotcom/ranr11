# -*- coding: utf-8 -*-
"""
Optimized LoRA hyperparameters by dataset size and VRAM tier.
Used when generating train_unsloth.py templates.
"""
from __future__ import annotations
from typing import Any


def estimate_pairs(dataset_path: str | None = None) -> int:
    from pathlib import Path
    from config_loader import workspace_dir
    p = Path(dataset_path) if dataset_path else workspace_dir() / "auto_learn" / "train_dataset.jsonl"
    if not p.is_file():
        return 0
    try:
        return sum(1 for line in p.open(encoding="utf-8", errors="ignore") if line.strip())
    except Exception:
        return 0


def recommend_lora(
    pairs: int | None = None,
    vram_gb: float | None = None,
    goal: str = "balanced",
) -> dict[str, Any]:
    """
    goal: efficient | balanced | quality
    Returns PEFT/Unsloth-oriented hyperparameters.
    """
    if pairs is None:
        pairs = estimate_pairs()
    if vram_gb is None:
        try:
            from memory_defaults import estimate_ram_gb
            # rough: assume consumer GPU ~ half system RAM if unknown
            vram_gb = min(24.0, max(6.0, estimate_ram_gb() * 0.5))
        except Exception:
            vram_gb = 12.0

    # Rank scales with data; avoid huge rank on tiny sets (overfit)
    if pairs < 50:
        r = 8
        epochs = 4
        lr = 2e-4
    elif pairs < 200:
        r = 16
        epochs = 3
        lr = 1.5e-4
    elif pairs < 1000:
        r = 32
        epochs = 2
        lr = 1e-4
    else:
        r = 64
        epochs = 2
        lr = 8e-5

    if goal == "efficient":
        r = max(4, r // 2)
        epochs = max(1, epochs - 1)
        lr = min(lr * 1.25, 3e-4)
    elif goal == "quality":
        r = min(128, int(r * 1.5))
        epochs += 1
        lr = max(lr * 0.75, 5e-5)

    # VRAM constraints
    if vram_gb < 8:
        r = min(r, 16)
        batch = 1
        grad_accum = 8
        cutoff = 1024
    elif vram_gb < 16:
        batch = 2
        grad_accum = 4
        cutoff = 2048
    else:
        batch = 4
        grad_accum = 2
        cutoff = 4096

    # Precise alpha via lora_alpha module
    alpha_meta = {"strategy": "double"}
    try:
        from lora_alpha import recommend_alpha_with_data, alpha_from_rank
        _a = recommend_alpha_with_data(int(r), int(pairs))
        alpha = int(_a.get("lora_alpha") or max(16, r * 2))
        alpha_meta = _a
    except Exception:
        alpha = max(16, r * 2)
        alpha_meta = {"strategy": "double", "lora_alpha": alpha}
    dropout = 0.05 if pairs < 100 else 0.0

    return {
        "ok": True,
        "pairs": pairs,
        "vram_gb_assumed": round(float(vram_gb), 1),
        "goal": goal,
        "lora_rank": int(r),
        "lora_alpha": int(alpha),
        "alpha_meta": alpha_meta,
        "lora_dropout": float(dropout),
        "learning_rate": float(lr),
        "num_epochs": int(epochs),
        "per_device_train_batch_size": int(batch),
        "gradient_accumulation_steps": int(grad_accum),
        "max_seq_length": int(cutoff),
        "warmup_ratio": 0.03,
        "weight_decay": 0.01,
        "lr_scheduler_type": "cosine",
        "target_modules": ["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"],
        "use_rslora": True,
        "use_gradient_checkpointing": True,
        "optim": "adamw_8bit",
        "packing": pairs >= 100,
        "seed": 42,
        "notes": [
            "رتبه پایین + داده کم = کمتر بیش‌برازش",
            "alpha ≈ 2×rank معمولاً پایدار است",
            "بعد از آموزش: merge → convert GGUF → quantize Q4_K_M",
        ],
    }


def render_unsloth_snippet(params: dict[str, Any], dataset_path: str, base_model: str, out_name: str) -> str:
    p = params
    return f'''# Auto-generated optimized LoRA config — Elf Ranr
# pairs≈{p.get("pairs")} rank={p.get("lora_rank")} alpha={p.get("lora_alpha")}

from unsloth import FastLanguageModel
import torch

max_seq_length = {p.get("max_seq_length")}
model, tokenizer = FastLanguageModel.from_pretrained(
    model_name="{base_model}",
    max_seq_length=max_seq_length,
    load_in_4bit=True,
)
model = FastLanguageModel.get_peft_model(
    model,
    r={p.get("lora_rank")},
    lora_alpha={p.get("lora_alpha")},
    lora_dropout={p.get("lora_dropout")},
    target_modules={p.get("target_modules")},
    bias="none",
    use_gradient_checkpointing=True,
    use_rslora={p.get("use_rslora", True)},
)

# Load dataset JSONL: {dataset_path}
# ... map instruction/input/output columns ...

from trl import SFTTrainer
from transformers import TrainingArguments

args = TrainingArguments(
    per_device_train_batch_size={p.get("per_device_train_batch_size")},
    gradient_accumulation_steps={p.get("gradient_accumulation_steps")},
    warmup_ratio={p.get("warmup_ratio")},
    num_train_epochs={p.get("num_epochs")},
    learning_rate={p.get("learning_rate")},
    fp16=not torch.cuda.is_bf16_supported(),
    bf16=torch.cuda.is_bf16_supported(),
    logging_steps=10,
    optim="adamw_8bit",
    weight_decay={p.get("weight_decay")},
    lr_scheduler_type="{p.get("lr_scheduler_type")}",
    output_dir="outputs_{out_name}",
)
# trainer = SFTTrainer(model=model, tokenizer=tokenizer, train_dataset=..., args=args, ...)
# trainer.train()
# model.save_lora("{out_name}_lora")
'''
