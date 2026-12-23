@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo.
echo 正在打包豆包体生成器...
echo.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\package.ps1"
if errorlevel 1 (
  echo.
  echo 打包没有完成。
  pause
  exit /b 1
)
echo.
echo 完成。把 release 文件夹里的压缩包发给对方。
pause
