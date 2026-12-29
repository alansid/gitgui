@echo off
chcp 65001 >nul
echo 正在打包 TeamGitGUI.exe（獨立單檔 Windows 桌面程式）...
cd /d "%~dp0"

".venv\Scripts\pyinstaller.exe" ^
  --noconfirm ^
  --clean ^
  --onefile ^
  --windowed ^
  --name "TeamGitGUI" ^
  --icon "assets\app_icon.ico" ^
  --exclude-module PySide6.QtWebEngineCore ^
  --exclude-module PySide6.QtWebEngineWidgets ^
  --exclude-module PySide6.QtWebEngineQuick ^
  --exclude-module PySide6.QtMultimedia ^
  --exclude-module PySide6.QtMultimediaWidgets ^
  --exclude-module PySide6.QtQuick ^
  --exclude-module PySide6.QtQml ^
  --exclude-module PySide6.Qt3DCore ^
  --exclude-module PySide6.Qt3DRender ^
  --exclude-module PySide6.QtPdf ^
  --exclude-module PySide6.QtPdfWidgets ^
  --exclude-module PySide6.QtCharts ^
  --exclude-module PySide6.QtSql ^
  --exclude-module PySide6.QtNetwork ^
  --exclude-module PySide6.QtBluetooth ^
  --exclude-module PySide6.QtPositioning ^
  --exclude-module PySide6.QtSensors ^
  --exclude-module PySide6.QtSerialPort ^
  --exclude-module PySide6.QtTest ^
  main.py

if %errorlevel% equ 0 (
  echo.
  echo ✅ 打包完成！輸出檔案位於：dist\TeamGitGUI.exe
) else (
  echo.
  echo ❌ 打包失敗，請檢查上方錯誤訊息。
)
pause
