@echo off
chcp 65001 >nul
cd /d "%~dp0"

if not exist "main.py" (
  echo Thieu main.py. Hay giai nen toan bo thu muc truoc khi build.
  pause
  exit /b 1
)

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
%PY% -m pip install -q --disable-pip-version-check -r requirements.txt pyinstaller
if errorlevel 1 (
  echo Khong cai duoc thu vien.
  pause
  exit /b 1
)

if not exist "assets\logo.ico" %PY% assets\make_logo.py

echo Dang dong goi PCDoctor.exe (mat khoang 1-2 phut)...
%PY% -m PyInstaller --noconfirm --clean PCDoctor.spec
echo.
if exist dist\PCDoctor.exe (
  echo Xong! File nam o: %cd%\dist\PCDoctor.exe
  echo Copy rieng file nay vao USB la chay duoc tren may khac, khong can cai Python.
  explorer dist
) else (
  echo Dong goi that bai, xem log ben tren.
)
pause
