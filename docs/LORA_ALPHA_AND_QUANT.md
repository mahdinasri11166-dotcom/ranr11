# LoRA alpha دقیق + Quantization

## Alpha
مقیاس LoRA = `alpha / rank`

| استراتژی | alpha | مقیاس |
|----------|-------|--------|
| equal | rank | 1.0 |
| double (پیشنهادی) | 2×rank | 2.0 |
| fixed16 | 16 | 16/rank |
| fixed32 | 32 | 32/rank |

داده کم → equal (ملایم‌تر). داده متوسط/زیاد → double.

## Quant (GGUF)
پیشنهاد عملی: **Q4_K_M** 
Win7/RAM کم: Q3_K_M یا Q4_K_S 
کیفیت بالا: Q5_K_M / Q6_K

تبدیل:
```bash
python convert_hf_to_gguf.py merged/ --outfile f16.gguf
./llama-quantize f16.gguf out-q4_k_m.gguf Q4_K_M
```
