# QLoRA در Elf Ranr

**QLoRA** = بارگذاری مدل پایه به‌صورت **4-bit (NF4 + double quant)** + آموزش فقط **LoRA adapter**.

## از داخل برنامه
تنظیمات → **آماده‌سازی QLoRA (4-bit)** 
یا ابزار Agent: `qlora_prepare`

خروجی در `workspace/finetune/qlora/`:
- `train_qlora.py`
- `qlora_config.json`
- snapshot دیتاست
- `README_QLORA.md`

## پیش‌نیاز اجرا (ماشین GPU)
```bash
pip install torch transformers datasets accelerate peft bitsandbytes trl
python train_qlora.py
```

## بعد از train
adapter → (merge) → convert_hf_to_gguf → llama-quantize Q4_K_M → `models/`
