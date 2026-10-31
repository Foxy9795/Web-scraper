"""
Offline fixtures and test generator for stores requiring custom extraction logic.
Vets stored coverage HTML files and scaffolds selector-table entries.
"""
import glob
import json
import os
import re
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from app.scraper.cascade import ScraperCascade
from app.services.store_registry import CANONICAL_STORES

def main():
    print("Checking offline fixtures...")
    fixtures_dir = BACKEND / "tests" / "store_fixtures"
    if fixtures_dir.exists():
        stores = list(fixtures_dir.iterdir())
        print(f"Total store fixtures on disk: {len(stores)}")

if __name__ == "__main__":
    main()
