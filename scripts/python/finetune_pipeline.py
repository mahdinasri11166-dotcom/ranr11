# -*- coding: utf-8 -*-
"""
Real weight-update path (LoRA / finetune → GGUF → load in app).

In-app responsibilities:
  - export dataset
  - generate train scripts (llama.cpp / unsloth templates)
  - register finished GGUF into models/
  - optional: run external CLI if present on PATH

Full GPU training is usually done outside the desktop runner.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import textwrap
from datetime import datetime
from pathlib import Path
from typing import Any

from config_loader import ROOT, workspace_dir, list_models


def _ft_dir() -> Path:
    d = workspace_dir() / "finetune"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _dataset() -> Path:
    return workspace_dir() / "auto_learn" / "train_dataset.jsonl"


def finetune_status() -> dict[str, Any]:
    ds = _dataset()
    pairs = 0
    if ds.is_file():
        with ds.open(encoding="utf-8", errors="replace") as f:
            pairs = sum(1 for _ in f)
    models = []
    try:
        models = [str(p) for p in list_models()]
    except Exception:
        models = []
    return {
        "ok": True,
        "dataset": str(ds) if ds.is_file() else None,
        "pairs": pairs,
        "models_dir": str(ROOT / "models"),
        "models_count": len(models),
        "finetune_dir": str(_ft_dir()),
        "pipeline": [
            "1. Learn topics → train_dataset.jsonl (auto_learn)",
            "2. finetune_prepare_scripts → scripts in workspace/finetune",
            "3. Run LoRA train on a GPU machine (unsloth or llama.cpp)",
            "4. Merge/convert to GGUF",
            "5. finetune_import_gguf → models/ then Load in UI",
        ],
    }


def finetune_prepare_scripts(
    base_model_hint: str = "base-model.gguf",
    out_name: str = "elf-ranr-lora",
) -> dict[str, Any]:
    """Write ready-to-run template scripts for Unsloth and llama.cpp."""
    val = finetune_validate_dataset()
    if not val.get("ok"):
        return {"ok": False, "error": "dataset invalid or empty", "validate": val}
    ds = _dataset()
    if not ds.is_file() or ds.stat().st_size < 10:
        return {
            "ok": False,
            "error": "dataset empty — first run learn_once / auto_learn_run_queue",
            "dataset": str(ds),
        }
    out = _ft_dir()
    # copy dataset snapshot
    snap = out / f"dataset_{datetime.now().strftime('%Y%m%d_%H%M%S')}.jsonl"
    shutil.copy2(ds, snap)

    
    # Optimized LoRA hyperparameters
    try:
        from lora_params import recommend_lora, render_unsloth_snippet, estimate_pairs
        _pairs = estimate_pairs(str(ds))
        _params = recommend_lora(pairs=_pairs, goal="balanced")
        (out / "lora_params.json").write_text(
            __import__("json").dumps(_params, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        opt_py = out / "train_unsloth_optimized.py"
        opt_py.write_text(
            render_unsloth_snippet(_params, str(snap), base_model_hint, out_name),
            encoding="utf-8",
        )
    except Exception as _lora_e:
        _params = {"ok": False, "error": str(_lora_e)}

    unsloth = out / "train_unsloth.py"
    unsloth.write_text(textwrap.dedent(f'''\
        # Template: Unsloth LoRA finetune (run on Linux/Windows with NVIDIA GPU)
        # pip install unsloth datasets transformers accelerate
        # Edit MODEL_NAME and paths, then: python train_unsloth.py

        from datasets import load_dataset
        from unsloth import FastLanguageModel
        import torch

        MODEL_NAME = "unsloth/llama-3-8b-bnb-4bit"  # change to your base
        DATA_PATH = r"{snap}"
        OUT_DIR = r"{out / out_name}"
        max_seq = 2048

        model, tokenizer = FastLanguageModel.from_pretrained(
            model_name=MODEL_NAME,
            max_seq_length=max_seq,
            load_in_4bit=True,
        )
        model = FastLanguageModel.get_peft_model(
            model,
            r=16,  # see train_unsloth_optimized.py + lora_params.json for tuned values
            target_modules=["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"],
            lora_alpha=16,
            lora_dropout=0,
            bias="none",
            use_gradient_checkpointing=True,
        )

        def fmt(ex):
            inst = ex.get("instruction") or ""
            inp = ex.get("input") or ""
            out = ex.get("output") or ""
            if inp:
                text = f"### Instruction:\\n{{inst}}\\n\\n### Input:\\n{{inp}}\\n\\n### Response:\\n{{out}}"
            else:
                text = f"### Instruction:\\n{{inst}}\\n\\n### Response:\\n{{out}}"
            return {{"text": text}}

        ds = load_dataset("json", data_files=DATA_PATH, split="train")
        ds = ds.map(fmt)

        # from trl import SFTTrainer ... (complete trainer setup per Unsloth docs)
        print("Dataset rows:", len(ds))
        print("Fill in SFTTrainer per https://github.com/unslothai/unsloth then save to", OUT_DIR)
        print("After train: merge LoRA and convert to GGUF with llama.cpp convert scripts.")
        '''), encoding="utf-8")

    llama_cpp = out / "train_llamacpp.md"
    llama_cpp.write_text(f'''# llama.cpp finetune / export path

Dataset snapshot: `{snap}`

## Typical flow
1. Start from a **base HF model** (not only GGUF) for training, or use tools that train on GGUF if available.
2. Train LoRA (Unsloth / axolotl / llama.cpp finetune examples).
3. Merge adapter into base weights.
4. Convert to GGUF:
   ```bash
   python convert_hf_to_gguf.py merged_model/ --outfile {out_name}.gguf
   ```
5. (Optional) quantize:
   ```bash
   ./llama-quantize {out_name}.gguf {out_name}-q4_k_m.gguf Q4_K_M
   ```
6. Copy GGUF into this app `models/` folder and press **Load**.

Base model hint from user: `{base_model_hint}`

App tool after file is ready:
```text
finetune_import_gguf path/to/{out_name}-q4_k_m.gguf
```
''', encoding="utf-8")

    bat = out / "IMPORT_GGUF.bat"
    bat.write_text(f'''@echo off
chcp 65001 >nul
echo Copy your trained .gguf into:
echo {ROOT / "models"}
echo Then open Elf Ranr → Models → Load
pause
''', encoding="utf-8")

    return {
        "ok": True,
        "dataset_snapshot": str(snap),
        "unsloth_script": str(unsloth),
        "llamacpp_guide": str(llama_cpp),
        "import_bat": str(bat),
        "next": "Run train on GPU machine, convert to GGUF, then finetune_import_gguf",
    }


def finetune_import_gguf(path: str, name: str = "") -> dict[str, Any]:
    """Copy a trained GGUF into models/ for loading in the UI."""
    src = Path(path or "")
    if not src.is_file():
        return {"ok": False, "error": f"file not found: {path}"}
    if src.suffix.lower() != ".gguf":
        return {"ok": False, "error": "only .gguf files supported"}
    dest_dir = ROOT / "models"
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest_name = (name or src.name).strip()
    if not dest_name.lower().endswith(".gguf"):
        dest_name += ".gguf"
    dest = dest_dir / dest_name
    shutil.copy2(src, dest)
    return {
        "ok": True,
        "path": str(dest),
        "size_mb": round(dest.stat().st_size / (1024 * 1024), 2),
        "hint": "Open Models page and Load this file",
    }


def finetune_list_outputs() -> dict[str, Any]:
    d = _ft_dir()
    files = []
    if d.is_dir():
        for p in sorted(d.iterdir()):
            if p.is_file():
                files.append({"name": p.name, "path": str(p), "size": p.stat().st_size})
    models = []
    md = ROOT / "models"
    if md.is_dir():
        for p in md.glob("*.gguf"):
            models.append({"name": p.name, "path": str(p), "size_mb": round(p.stat().st_size / (1024**2), 2)})
    return {"ok": True, "finetune_files": files, "gguf_models": models}


def finetune_validate_dataset() -> dict[str, Any]:
    """Validate train_dataset.jsonl structure before finetune."""
    ds = _dataset()
    if not ds.is_file():
        return {"ok": False, "error": "dataset missing", "path": str(ds)}
    good = bad = 0
    samples = []
    with ds.open(encoding="utf-8", errors="replace") as f:
        for i, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
                if not isinstance(obj, dict) or not (obj.get("instruction") and obj.get("output")):
                    bad += 1
                    continue
                good += 1
                if len(samples) < 3:
                    samples.append({"instruction": str(obj.get("instruction"))[:80], "output_len": len(str(obj.get("output") or ""))})
            except Exception:
                bad += 1
    return {
        "ok": good > 0,
        "good_pairs": good,
        "bad_lines": bad,
        "path": str(ds),
        "samples": samples,
        "ready_for_scripts": good >= 3,
    }


FINETUNE_TOOLS = {
    "finetune_validate_dataset": finetune_validate_dataset,

    "finetune_status": finetune_status,
    "finetune_prepare_scripts": finetune_prepare_scripts,
    "finetune_import_gguf": finetune_import_gguf,
    "finetune_list_outputs": finetune_list_outputs,
}
