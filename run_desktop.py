"""
run_desktop.py — Desktop GUI Launcher for Antigravity / PriceHound.

Launches the native desktop application (PyWebview with Windows taskbar integration
or Tkinter fallback).
"""

import sys
import os
from pathlib import Path

# Ensure scraper package root is on sys.path
SCRAPER_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRAPER_ROOT))

from desktop.app import main

if __name__ == "__main__":
    main()
