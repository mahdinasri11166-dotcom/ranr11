Windows 7 model backend
=======================
llama-cpp-python wheels often fail on Win7 (WinError 127 / SetThreadInformation).

Use a Win7-compatible llama.cpp build:

 https://github.com/Amengh/llama.cpp-windows7

Build with:
 - CMake 3.19.x (last supporting Win7)
 - MinGW-w64 OR Visual Studio 2019

Copy output here:
 bin\llama-server.exe
 (optional) bin\llama-cli.exe

Then in Elf Ranr: Models → Load
The app starts the server and chats via HTTP (OpenAI-compatible API).

Windows 10/11 can keep using in-process llama-cpp-python.
