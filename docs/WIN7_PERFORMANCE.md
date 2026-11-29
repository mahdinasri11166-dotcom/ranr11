# بهینه‌سازی عملکرد ویندوز ۷ — Elf Ranr

## اصول
- فقط CPU (`n_gpu_layers=0`)
- context کوچک (۵۱۲–۱۵۳۶)
- batch ≤ ۱۲۸
- max_tokens ≤ ۲۵۶–۳۸۴
- مدل ۱B–۳B با Q3_K_M / Q4_K_S
- ترجیح `llama-server` سازگار Win7 در `bin\`

## پروفایل
`profiles/win7_performance.ini`

## اگر کند است
1. مدل کوچک‌تر / quant سبک‌تر
2. ctx را کم کنید
3. برنامه‌های پس‌زمینه را ببندید
4. از مسیر server به‌جای in-process استفاده کنید

توسعه نو — newdevelopmentir@gmail.com
