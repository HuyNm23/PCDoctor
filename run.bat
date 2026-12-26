@echo off
chcp 65001 >nul
cd /d "%~dp0"

rem Neu da co ban .exe thi chay luon, khong can Python
if exist "PCDoctor.exe" ( start "" "PCDoctor.exe" & exit /b 0 )
if exist "release\PCDoctor.exe" ( start "" "release\PCDoctor.exe" & exit /b 0 )
if exist "dist\PCDoctor.exe" ( start "" "dist\PCDoctor.exe" & exit /b 0 )

if not exist "main.py" goto :missing
if not exist "collectors.py" goto :missing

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
  echo Cach de nhat: tai file PCDoctor.exe tren GitHub va bam dup la chay, khong can Python.
  echo Hoac cai Python tu https://www.python.org/downloads/ va tick "Add python.exe to PATH".
  echo.
  pause
  exit /b 1
)

%PY% -c "import customtkinter, psutil, PIL" >nul 2>&1
if not errorlevel 1 goto :start

echo Dang cai thu vien can thiet (chi lan dau)...
%PY% -m pip install -q --disable-pip-version-check psutil customtkinter pillow
if errorlevel 1 (
  echo.
  echo Khong cai duoc thu vien. Kiem tra ket noi mang roi chay lai.
  pause
  exit /b 1
)

:start
start "" %PYW% main.py
exit /b 0

:missing
echo.
echo Thieu file cua chuong trinh (main.py / collectors.py)!
echo Neu ban vua tai file ZIP: hay chuot phai vao file ZIP, chon "Extract All" (Giai nen tat ca),
echo roi mo thu muc vua giai nen va chay lai run.bat.
echo.
pause
exit /b 1
