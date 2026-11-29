# پایداری Win7 (v4.26)

## قفل llama-cpp
- در CI برای `python38` فقط: 0.2.20 → 0.2.26 → 0.2.55
- بعد از import موفق: `LLAMA_WIN7_LOCKED.txt` داخل tree
- **هرگز** chرخ abetlen جدید روی python38 نصب نمی‌شود

## لود مدل
1. تلاش llama-server در bin (در صورت وجود)
2. in-process با ctx≤2048 و ngl=0
3. شکست SetThreadInformation → دیالوگ «تعمیر خودکار»

## بیلد
- 3.11 اجباری برای EXE
- 3.8 اختیاری؛ وضعیت در `profiles/WIN7_STATUS.txt`
