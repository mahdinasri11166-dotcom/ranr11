# لود مدل روی ویندوز ۷ با llama-server

## مشکل
`llama-cpp-python` روی Win7 اغلب با خطای KERNEL32 / WinError 127 شکست می‌خورد.

## راه‌حل
استفاده از باینری سازگار Win7 از فورک:

https://github.com/Amengh/llama.cpp-windows7

### ساخت
1. کلون مخزن
2. CMake **3.19.x**
3. MinGW-w64 یا Visual Studio 2019
4. خروجی: `llama-server.exe`

### نصب در Runner
کپی به:

```text
%LOCALAPPDATA%\Elf-Ranr\bin\llama-server.exe
```

### استفاده
صفحه **مدل‌ها** → **لود**

Runner سرور را با subprocess اجرا می‌کند و چت را از HTTP می‌گیرد.

### اجبار روی همه ویندوزها
```bat
set GGUF_FORCE_SERVER=1
```
