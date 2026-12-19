@echo off
title SIPPJ Bali - Dinas PUPR Provinsi Bali
cd /d "%~dp0"
echo Menjalankan SIPPJ Bali di http://127.0.0.1:5000 ...
start "" "http://127.0.0.1:5000"
if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" app.py
) else if exist "venv\Scripts\python.exe" (
    "venv\Scripts\python.exe" app.py
) else (
    python app.py
)
pause
