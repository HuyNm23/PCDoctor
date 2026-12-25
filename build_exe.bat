@echo off
chcp 65001 >nul
cd /d "%~dp0"

set "PY="
py -3 -c "import sys" >nul 2>&1
if not errorlevel 1 (
  set "PY=py -3"
) else (
  python -c "import sys" >nul 2>&1
  if not errorlevel 1 set "PY=python"
)

if "%PY%"=="" (
  echo Khong tim thay Python! Hay cai Python va tick "Add python.exe to PATH".
  pause
  exit /b 1
)

echo Dang cai thu vien va PyInstaller...
%PY% -m pip install -q -r requirements.txt pyinstaller
echo Dang dong goi PCDoctor.exe (mat khoang 1-2 phut)...
%PY% -m PyInstaller --noconfirm --onefile --windowed --uac-admin --name PCDoctor ^
  --collect-data customtkinter main.py
echo.
if exist dist\PCDoctor.exe (
  echo Xong! File nam o: %cd%\dist\PCDoctor.exe
  explorer dist
) else (
  echo Dong goi that bai, xem log ben tren.
)
pause
