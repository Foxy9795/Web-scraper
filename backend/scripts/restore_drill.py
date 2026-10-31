"""Restore drill on demand (the same check the server runs monthly): newest DB backup -> integrity check -> restore to a temp file -> row counts vs the live database.

    python scripts/restore_drill.py --out ../docs/coverage/restore_drill_2026-10-30.json
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.services.db_backup import restore_drill  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--backups", default="")
    ap.add_argument("--live", default="")
    ap.add_argument("--out", default="")
    a = ap.parse_args()
    report = restore_drill(Path(a.backups) if a.backups else None, Path(a.live) if a.live else None)
    text = json.dumps(report, indent=1)
    if a.out:
        Path(a.out).write_text(text, encoding="utf-8")
    print(text)
    return 0 if report.get("ok") else 2


if __name__ == "__main__":
    sys.exit(main())
