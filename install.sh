#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
set -euo pipefail
# Install system packages only. No Windows install, service, or AVB changes.
if ! command -v apt-get >/dev/null 2>&1; then
    echo "This helper supports Ubuntu/Debian. Install Python 3, PyGObject (Gio/GLib), Pillow and playerctl manually." >&2
    exit 1
fi
if ! /usr/bin/python3 -c 'from gi.repository import Gio, GLib; from PIL import Image' >/dev/null 2>&1 || ! command -v playerctl >/dev/null 2>&1; then
    if [[ $(id -u) -eq 0 ]]; then
        apt-get install python3-gi python3-pil playerctl
    else
        sudo apt-get install python3-gi python3-pil playerctl
    fi
fi
/usr/bin/python3 -c 'from gi.repository import Gio, GLib; from PIL import Image; print("Python dependencies: OK")'
playerctl --version
if ! command -v powershell.exe >/dev/null 2>&1; then
    echo "Note: powershell.exe not found. Windows interop is required for live mode; --demo can be used on Linux." >&2
fi
echo "Ready. Run ./start.sh as your normal WSL user."
