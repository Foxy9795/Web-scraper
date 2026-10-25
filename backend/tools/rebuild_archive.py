"""Rebuild the permanent per-product archive (DATA_DIR/products) from the database. Idempotent; writes only under DATA_DIR/products.

    python tools/rebuild_archive.py                 every product
    python tools/rebuild_archive.py --product 12    one product
    python tools/rebuild_archive.py --root D:/x    write to another folder (e.g. a dry copy)

Run from the backend folder with PYTHONPATH=. (the DB and DATA_DIR are the app's own: DATABASE_URL / PRICEHOUND_DATA_DIR).
"""
import argparse
import asyncio
import sys
from pathlib import Path

_BACKEND = Path(__file__).resolve().parent.parent
# backend only: the scraper root holds a legacy "app" package with an __init__.py that would shadow backend/app (a namespace package)
sys.path.insert(0, str(_BACKEND))


async def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--product", type=int, default=None, help="only this product id")
    ap.add_argument("--root", default=None, help="archive folder (default DATA_DIR/products)")
    args = ap.parse_args()
    from app.core.database import async_session_factory, engine
    from app.services import product_archive as pa
    root = Path(args.root) if args.root else pa.archive_root()
    result = await pa.rebuild_all(async_session_factory, args.product, root)
    await engine.dispose()
    print(f"archive: {result['products']} product(s) written, {result['failed']} failed -> {root}")
    return 1 if result["failed"] else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
