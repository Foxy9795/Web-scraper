"""The README must quote the registry's real store count and the dashboard's real port (it said 850 stores and port 3000 long after both changed)."""
from pathlib import Path

from app.services.store_registry import CANONICAL_STORES

README = Path(__file__).resolve().parents[2] / "README.md"


def test_the_readme_quotes_the_real_store_count():
    text = README.read_text(encoding="utf-8")
    assert f"{len(CANONICAL_STORES):,} stores" in text, f"README.md must say '{len(CANONICAL_STORES):,} stores' (the registry size); update the status paragraph under 'Store coverage'"


def test_the_readme_names_the_launchers_dashboard_port():
    text = README.read_text(encoding="utf-8")
    assert "localhost:3010" in text
