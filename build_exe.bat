@echo off
setlocal EnableDelayedExpansion
cd /d "%~dp0"

set "PYI=.venv\Scripts\pyinstaller.exe"
if not exist "%PYI%" (
    echo [ERROR] %PYI% not found.
    echo Run: .venv\Scripts\python.exe -m pip install -r requirements.txt pyinstaller
    pause
    exit /b 1
)

echo [1/3] Cleaning old build and spec files...
if exist "build" rmdir /s /q "build"
del /q "*.spec" >nul 2>&1

set "ADB_ARGS="
if exist "platform-tools" (
    for %%F in (adb.exe AdbWinApi.dll AdbWinUsbApi.dll) do (
        if exist "platform-tools\%%F" (
            set "ADB_ARGS=!ADB_ARGS! --add-binary "platform-tools\%%F;platform-tools""
        )
    )
)

echo [2/3] Building SceneShift.exe via .venv...
"%PYI%" --noconfirm --onefile --windowed --clean ^
  --name "SceneShift" ^
  --icon app.ico ^
  --paths "." ^
  --hidden-import PySide6.QtCore ^
  --hidden-import PySide6.QtGui ^
  --hidden-import PySide6.QtWidgets ^
  --hidden-import PySide6.QtNetwork ^
  --hidden-import PySide6.QtSvg ^
  --hidden-import pycaw ^
  --hidden-import comtypes ^
  --hidden-import keyboard ^
  --hidden-import psutil ^
  --add-data "arrow.svg;." ^
  !ADB_ARGS! ^
  main.py

echo.
echo [3/3] Checking result...
if exist "dist\SceneShift.exe" (
    echo Build complete: dist\SceneShift.exe
) else (
    echo [ERROR] Build failed.
    exit /b 1
)
pause
