@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
if not exist "runtime\pythonw.exe" goto incomplete
if not exist "app\portable.flag" goto incomplete
start "" "%~dp0runtime\pythonw.exe" -I -B "%~dp0start.py" --mfd
exit /b 0
:incomplete
echo 请先完整解压 ZIP，再双击此文件。
pause
exit /b 1
