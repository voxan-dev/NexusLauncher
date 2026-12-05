@echo off
rem Baut NexusLauncher.exe (eine Datei, ohne Konsole).
python -m pip install --upgrade pyinstaller certifi "pywebview>=5"
python -m PyInstaller --onefile --windowed --name NexusLauncher --icon nexus.ico --collect-all webview nexus_launcher.py
echo.
echo Fertig: dist\NexusLauncher.exe
pause
