@echo off
cd /d "%~dp0"
title 豆包体生成器
echo 豆包体生成器
echo.

if not exist "%~dp0server.py" goto missing_files
if not exist "%~dp0scripts\start.ps1" goto missing_files
if not exist "%~dp0static\index.html" goto missing_files
if not exist "%~dp0prompts\system.txt" goto missing_files
if not exist "%~dp0README.md" goto missing_files

where powershell >nul 2>nul
if errorlevel 1 goto missing_powershell

powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\start.ps1"
set "ERR=%ERRORLEVEL%"
if not "%ERR%"=="0" goto failed

echo.
echo 可以关闭本窗口。
pause
exit /b 0

:missing_files
echo 启动失败：找不到程序文件。
echo.
echo 请先解压整个文件夹，再打开解压后文件夹里的 启动.bat。
echo 不要单独打开、复制或下载这一个 bat 文件。
echo 完整文件夹里应同时有：启动.bat、scripts、server.py、static、prompts、README.md。
echo.
echo 当前目录：%CD%
echo.
pause
exit /b 1

:missing_powershell
echo 启动失败：这台电脑找不到 PowerShell，无法继续启动。
echo.
pause
exit /b 1

:failed
echo.
echo 启动失败。请看上面的中文说明。
echo 如果窗口内容看不清，请确认已经解压整个文件夹，并且本机已安装 Python 3.10 或更新版本。
echo.
pause
exit /b 1
