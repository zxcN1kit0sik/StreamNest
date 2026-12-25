@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
python -B -c "import sys; sys.exit(sys.version_info < (3, 10))" >nul 2>&1
if errorlevel 1 goto need_python
python -B -c "from PySide6 import QtCore, QtWidgets, QtGui, QtSvg; import yt_dlp" >nul 2>&1
if errorlevel 1 goto need_packages
where pythonw.exe >nul 2>&1
if errorlevel 1 goto console
start "" pythonw.exe -B "%~dp0twitch_downloader.py"
exit /b 0

:console
python -B twitch_downloader.py
if errorlevel 1 pause
exit /b

:need_python
echo Для StreamNest нужен Python 3.10 или новее с доступом через PATH.
echo https://www.python.org/downloads/windows/
pause
exit /b 1

:need_packages
echo Установите библиотеки для StreamNest командой
echo python -m pip install --upgrade -r requirements.txt
echo Затем повторно откройте этот файл.
pause
exit /b 1
