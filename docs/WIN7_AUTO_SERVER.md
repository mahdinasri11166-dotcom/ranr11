# llama-server خودکار برای ویندوز ۷

## در GitHub Actions
1. `llama-server-win10.exe` از ریلیز رسمی ggml (اختیاری)
2. کلون و بیلد **Amengh/llama.cpp-windows7** با MinGW و `_WIN32_WINNT=0x0601`
3. خروجی: `bin/llama-server.exe` و `bin/llama-server-win7.exe`

## موقع نصب
پوشه `bin\` داخل Setup کپی می‌شود.

## در برنامه
روی Win7 اول `llama-server-win7.exe` سپس `llama-server.exe` انتخاب می‌شود و مدل از HTTP لود می‌شود.

## اگر بیلد CI شکست بخورد
workflow با `continue-on-error` ادامه می‌دهد؛ در آن صورت دوباره از Win10 استفاده کنید یا باینری Win7 را دستی در `bin\` بگذارید.
