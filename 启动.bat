@echo off
chcp 65001 >nul
cd /d "%~dp0"
if not exist ".venv\Scripts\pythonw.exe" (
  echo 正在准备运行环境，第一次会稍久...
  py -3 -m venv .venv
  if errorlevel 1 goto fail
  ".venv\Scripts\python.exe" -m pip install -r "%~dp0requirements.txt"
  if errorlevel 1 goto fail
)
start "" "%~dp0.venv\Scripts\pythonw.exe" "%~dp0app.py"
exit /b 0

:fail
echo 环境没有准备好。请在这个文件夹打开命令行，运行 py -3 app.py 查看原因。
pause
exit /b 1
