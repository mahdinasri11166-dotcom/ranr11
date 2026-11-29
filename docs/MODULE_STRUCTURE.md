# ساختار ماژول‌ها — Elf Ranr

## لایه‌ها
| لایه | نقش | نمونه |
|------|-----|--------|
| **core** | بارگذاری مدل، تنظیمات، سخت‌افزار | engine, config_loader |
| **ui** | رابط و mixinها | app_hub, chat_ui, ui_theme |
| **agent** | ابزار و دروازه | agent_tools, tool_gate |
| **learn** | دیتاست و QLoRA | continuous_learn, qlora_pipeline |
| **memory** | سشن، RAG، کش | session_store, rag_local |
| **ops** | نصب، doctor، آپدیت | first_run_wizard |

## نقطه ورود UI
`app_hub.py` + `hub_bootstrap.bind_all_ui` برای theme همه mixinها.

نقشهٔ برنامه‌ای: `modules_map.py` → `describe()`.

توسعه نو — newdevelopmentir@gmail.com
