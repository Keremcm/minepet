@echo off
rem Builds dist\MinePet\MinePet.exe on Windows. Needs Python 3.11+ from python.org (tick "Add to PATH").
rem Run from the project folder:  packaging\windows\build.bat
cd /d "%~dp0\..\.."
python -m venv .winvenv || goto :err
call .winvenv\Scripts\activate.bat || goto :err
python -m pip install --upgrade pip pyinstaller PyQt6 || goto :err
python -c "from PyQt6.QtGui import QGuiApplication, QImage; import sys; a=QGuiApplication(sys.argv[:1]); QImage('minepet/assets/skins/default.png').copy(8,8,8,8).scaled(256,256).save('packaging/windows/icon.ico')"
pyinstaller --noconfirm --windowed --name MinePet --icon packaging\windows\icon.ico ^
  --add-data "minepet\assets;minepet\assets" main.py || goto :err
echo.
echo Done: dist\MinePet\MinePet.exe  (zip the whole dist\MinePet folder and send it)
pause
exit /b 0
:err
echo Build failed.
pause
exit /b 1
