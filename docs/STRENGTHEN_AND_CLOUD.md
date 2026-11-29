# قوی‌تر شدن واقعی + ابر + ریسک + بازخورد

## مسیر وزن واقعی (LoRA)
1. سوییچ «یادگیری پیوسته» روشن
2. چت / فایل / ابزار — جفت‌ها در `workspace/auto_learn/train_dataset.jsonl`
3. بازخورد 👍 جفت‌های خوب را تقویت می‌کند
4. تنظیمات → آماده‌سازی LoRA
5. اجرای اسکریپت روی ماشین GPU و اتصال adapter

## API ابری
`profiles/cloud_api.json` یا متغیر محیطی:
- OPENAI_API_KEY
- XAI_API_KEY (Grok)
- DEEPSEEK_API_KEY
- GEMINI_API_KEY

در چت: دکمه ☁ ابری

## ریسک سایبری
`cyber_risk.assess_tool` — سطح low/medium/high/critical + کنترل‌ها

## بازخورد
👍 / 👎 در چت → `workspace/feedback/ratings.jsonl` + ارتقا به دیتاست
