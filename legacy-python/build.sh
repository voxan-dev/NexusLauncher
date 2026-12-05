#!/usr/bin/env bash
# Builds dist/NexusLauncher (one file) on Linux. Needs Python 3.10+ with Tkinter.
set -euo pipefail
cd "$(dirname "$0")"
python3 -m pip install --upgrade pyinstaller certifi "pywebview>=5" keyring
python3 -m PyInstaller --onefile --windowed --name NexusLauncher --collect-all webview nexus_launcher.py
echo "Done: dist/NexusLauncher"
