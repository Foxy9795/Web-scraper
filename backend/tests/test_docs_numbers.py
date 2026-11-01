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


def test_readme_coverage_figures_match_the_crawl_file_to_the_digit():
    """The README's coverage paragraph is computed from backend/coverage_2000.jsonl by scripts/post_crawl_report.py: the counts it quotes must be the file's."""
    import sys
    from pathlib import Path
    backend = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(backend / "scripts"))
    import post_crawl_report as pcr
    base = pcr.tally(pcr.load(backend / "coverage_2000.jsonl"))
    readme = (backend.parent / "README.md").read_text(encoding="utf-8")
    for needle in (f"{base['stores']:,} of the 2,000", f"{base['priced_clean']:,} ({base['priced_clean_pct']}%", f"{base['priced_all']:,} ({base['priced_all_pct']}%)",
                   f"{base['priced_all_no_reader']:,} ({base['priced_all_no_reader_pct']}%)", f"164 of those" if base["reader_only"] == 164 else f"{base['reader_only']} of those"):
        assert needle in readme, f"README does not quote {needle!r}"
