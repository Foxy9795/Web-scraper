"""
run_server.py — High-Performance FastAPI Server Launcher.

Runs the complete PriceHound / Antigravity Web Intelligence Backend with 139+ REST APIs,
database migrations, live price tracking, scheduler, and multi-tier scraping engine.
"""

import sys
import uvicorn
from pathlib import Path

# Resolve app from the maintained backend package.
SCRAPER_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRAPER_ROOT / "backend"))

def main():
    print("=" * 70)
    print("  STARTING ANTIGRAVITY / PRICEHOUND ENTERPRISE BACKEND SERVER")
    print("  Host: http://127.0.0.1:8010 | Docs: http://127.0.0.1:8010/docs")
    print("=" * 70)
    uvicorn.run("app.main:app", host="127.0.0.1", port=8010, reload=False, log_level="info")

if __name__ == "__main__":
    main()
