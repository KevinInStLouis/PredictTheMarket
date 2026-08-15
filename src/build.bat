@echo off
set SRCDIR=%~dp0
set CC=gcc
set CFLAGS=-O2 -Wall -std=c99 -shared
set LIBS=-luser32 -lgdi32 -lcrypt32 -lshell32

echo Building vn_core.dll...
%CC% %CFLAGS% -o "%SRCDIR%..\vn_core.dll" "%SRCDIR%vn_core.c" "%SRCDIR%debug_log.c" "%SRCDIR%screenshot.c" "%SRCDIR%input_sim.c" "%SRCDIR%hotkey.c" "%SRCDIR%cJSON.c" %LIBS% -Wl,--out-implib,"%SRCDIR%..\vn_core.lib"

if %ERRORLEVEL% NEQ 0 (
    echo BUILD FAILED
    exit /b 1
)

echo BUILD SUCCESS: vn_core.dll
echo.
