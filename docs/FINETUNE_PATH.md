# مسیر وزن واقعی (LoRA → GGUF)

1. در چت: موضوعات را یاد بگیر → `workspace/auto_learn/train_dataset.jsonl`
2. مرکز ابزار → **مسیر وزن (LoRA)** یا ابزار `finetune_prepare_scripts`
3. روی سیستم GPU اسکریپت Unsloth / راهنمای llama.cpp را اجرا کن
4. مدل ادغام‌شده را به GGUF تبدیل کن
5. `finetune_import_gguf` یا کپی در `models/` → **لود**

چت به‌تنهایی وزن را عوض نمی‌کند؛ فقط دیتاست و RAG می‌سازد.
