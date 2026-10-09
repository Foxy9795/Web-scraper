"""
Download the browsers the scraper's browser layers need (Camoufox Firefox + Playwright Chromium). Safe to re-run.

    python scripts/install_browsers.py [camoufox] [playwright]
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.scraper import browser_setup  # noqa: E402


def main() -> int:
    engines = tuple(a for a in sys.argv[1:] if a in browser_setup.FIX_COMMANDS) or ("camoufox", "playwright")
    print("Browser status before:", browser_setup.status())
    results = browser_setup.install_browsers(engines)
    print("Browser status after: ", browser_setup.status())
    failed = [e for e, ok in results.items() if not ok]
    if failed:
        print(f"Could not install: {', '.join(failed)}. The scraper still works without them; the cascade skips those layers.")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
