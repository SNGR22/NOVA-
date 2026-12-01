@echo off
rem Builds NOVA into dist\NOVA\NOVA.exe and dist\NOVA-windows.zip. Needs Python 3.10-3.12 on Windows.
setlocal
echo Installing build tools...
python -m pip install --upgrade pip || goto :fail
python -m pip install -r requirements.txt pyinstaller || goto :fail
python make_icon.py || goto :fail
echo Building NOVA...
python -m PyInstaller --noconfirm --clean --windowed --name NOVA --icon nova.ico ^
  --collect-all speech_recognition ^
  --collect-submodules pyttsx3 --hidden-import pyttsx3.drivers.sapi5 ^
  --collect-submodules comtypes ^
  --collect-submodules pycaw ^
  --collect-submodules screen_brightness_control ^
  --exclude-module faster_whisper --exclude-module numpy ^
  nova.py || goto :fail
powershell -NoProfile -Command "Compress-Archive -Path dist\NOVA -DestinationPath dist\NOVA-windows.zip -Force" || goto :fail
echo.
echo Done. Run dist\NOVA\NOVA.exe, or share dist\NOVA-windows.zip
exit /b 0
:fail
echo Build failed. Scroll up for the error.
exit /b 1
