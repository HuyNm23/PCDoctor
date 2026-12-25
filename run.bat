@echo off
chcp 65001 >nul
cd /d "%~dp0"

set "PY="
set "PYW="
py -3 -c "import sys" >nul 2>&1
if not errorlevel 1 (
  set "PY=py -3"
  set "PYW=pyw -3"
) else (
  python -c "import sys" >nul 2>&1
  if not errorlevel 1 (
    set "PY=python"
    set "PYW=pythonw"
  )
)

if "%PY%"=="" (
  echo.
  echo Khong tim thay Python tren may!
  echo Hay cai Python tu https://www.python.org/downloads/
  echo va nho tick o "Add python.exe to PATH" khi cai.
  echo.
  pause
  exit /b 1
)

echo Dang kiem tra va cai thu vien can thiet...
%PY% -m pip install -q -r requirements.txt
if errorlevel 1 (
  echo.
  echo Khong cai duoc thu vien. Kiem tra ket noi mang hoac thu chay lai bang quyen Admin.
  pause
  exit /b 1
)

%PY% -c "import customtkinter, psutil" >nul 2>&1
if errorlevel 1 (
  echo.
  echo Thu vien chua san sang. Thu chay: %PY% -m pip install -r requirements.txt
  pause
  exit /b 1
)

start "" %PYW% main.py
