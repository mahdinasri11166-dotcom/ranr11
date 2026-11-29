# فرمت‌های مدل

| فرمت | موتور | نیاز |
|------|--------|------|
| **.gguf** | llama-cpp (اصلی) | داخل Setup |
| **.safetensors** / پوشه HF | transformers+torch | اختیاری |
| **.pt / .pth** | torch | معمولاً + config.json |
| **.onnx** | onnxruntime | اختیاری |

توصیه: روی Win7 و سیستم ضعیف همان GGUF.
