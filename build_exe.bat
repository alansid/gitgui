@echo off
chcp 65001 >nul
echo 正在打包 TeamGitGUI.exe（PyWebView + Modern Web UI 精簡單檔版）...
cd /d "%~dp0"

".venv\Scripts\pyinstaller.exe" ^
  --noconfirm ^
  --clean ^
  --onefile ^
  --windowed ^
  --name "TeamGitGUI" ^
  --icon "assets\app_icon.ico" ^
  --add-data "web;web" ^
  --add-data "assets\app_icon.ico;assets" ^
  --exclude-module PySide6 ^
  --exclude-module shiboken6 ^
  --exclude-module tkinter ^
  main.py

if %errorlevel% equ 0 (
  echo.
  echo ✅ 打包完成！輸出檔案位於：dist\TeamGitGUI.exe
) else (
  echo.
  echo ❌ 打包失敗，請檢查上方錯誤訊息。
)
pause
