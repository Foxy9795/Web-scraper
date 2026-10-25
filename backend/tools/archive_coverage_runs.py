"""File every coverage / owner-browser / triage run and the tracked price history into DATA_DIR/store_archive, then group the
same product across stores into DATA_DIR/product_groups. Read-only on sources; idempotent; writes only under those two folders
(plus a small product_group.json link inside each tracked product folder).

    python tools/archive_coverage_runs.py                    import everything, then rebuild groups
    python tools/archive_coverage_runs.py --groups-only      only rebuild product_groups from store_archive
    python tools/archive_coverage_runs.py --no-pages --no-tracked --no-groups
    python tools/archive_coverage_runs.py --data-dir D:/x    write somewhere else (dry copy)

Run from the backend folder: PYTHONPATH=<abs backend> python tools/archive_coverage_runs.py
"""
import argparse
import json
import sys
from pathlib import Path

_BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_BACKEND))      # backend only: the scraper root has a legacy "app" package that would shadow backend/app


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data-dir", default=None, help="DATA_DIR (default: the app's own)")
    ap.add_argument("--repo-root", default=str(_BACKEND.parent), help="folder holding backend/ and docs/coverage/")
    ap.add_argument("--groups-only", action="store_true")
    ap.add_argument("--no-pages", action="store_true", help="skip copying raw pages")
    ap.add_argument("--no-tracked", action="store_true", help="skip tracked-product price history")
    ap.add_argument("--no-groups", action="store_true")
    args = ap.parse_args()
    from app.core.config import settings
    data_dir = Path(args.data_dir or settings.DATA_DIR)
    if args.groups_only:
        from app.services.product_groups import rebuild_groups
        res = {"groups": rebuild_groups(data_dir)}
    else:
        from app.services.store_archive_import import run_import
        res = run_import(Path(args.repo_root), data_dir, with_tracked=not args.no_tracked, with_pages=not args.no_pages,
                         with_groups=not args.no_groups, log=lambda m: print(m, flush=True))
    print(json.dumps(res, indent=2, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
