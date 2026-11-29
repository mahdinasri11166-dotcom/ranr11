# سازگاری ویندوز ۷ / ۸ / ۱۰ / ۱۱

## تشخیص
| OS | کلاس | Python توکار |
|----|------|----------------|
| Windows 7 (6.1) | legacy | `python38` |
| Windows 8.0 (6.2) | legacy | `python38` |
| Windows 8.1 (6.3) | modern | `python` 3.11 |
| Windows 10 / 11 | modern | `python` 3.11 |

`GGUF_OS_CLASS` از `detect_windows.bat` به فرآیند GUI می‌رسد.

## اجرای مدل روی Win7
1. فقط **`.gguf`** (نه safetensors/torch)
2. quant سبک‌تر: **Q4_K_M** یا Q3
3. `n_ctx ≤ 2048` ، `n_gpu_layers = 0`
4. ترجیح: `llama-server` سازگار Win7 در `bin\` ؛ وگرنه `llama-cpp-python` داخل `python38`
5. اگر load شکست → `scripts\post_install_bootstrap.bat` و/یا Setup کامل از Actions

## Win 8.1 / 10 / 11
- موتور اصلی: llama-cpp داخل `python\`
- GPU layers در صورت CUDA اختیاری
- ctx پیش‌فرض 4096

## GitHub چه می‌گذارد؟
- Python 3.11 + پکیج‌های هسته (اجباری)
- Python 3.8 + تلاش برای همان پکیج‌ها (در صورت موفقیت CI)
- اگر 3.8/llama کامل نباشد → bootstrap بعد از نصب
