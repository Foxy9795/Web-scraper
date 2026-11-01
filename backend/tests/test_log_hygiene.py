"""Secrets must not reach the log: a webhook URL carries a token (Discord, Slack), so only its host may be logged."""
import re
from pathlib import Path

APP = Path(__file__).resolve().parents[1] / "app"
SECRET = re.compile(r"\{[^}]*\b(webhook_url|api_key|secret_key|password|access_token|refresh_token|authorization)\b[^}]*\}", re.I)


def _hits(text: str, name: str):
    lines = text.splitlines()
    for number, line in enumerate(lines, 1):
        if re.search(r"\blogger\.\w+\(", line):
            call = " ".join(lines[number - 1: number + 3])          # a call can continue on the next lines
            if SECRET.search(call) and "urlparse(" not in call:
                yield f"{name}:{number}: {line.strip()[:120]}"


def test_no_logger_call_prints_a_webhook_url_or_a_secret():
    hits = []
    for path in APP.rglob("*.py"):
        if "antigravity_port" in path.parts:
            continue
        hits.extend(_hits(path.read_text(encoding="utf-8", errors="ignore"), str(path.relative_to(APP))))
    assert not hits, "secrets in log lines:\n" + "\n".join(hits)


def test_the_scan_itself_catches_a_multi_line_call_and_accepts_a_host_only_line():
    bad = 'logger.info(\n    f"delivered to {webhook_url}"\n)\n'
    good = 'logger.info(f"delivered (host: {urlparse(webhook_url).hostname})")\n'
    assert list(_hits(bad, "x.py"))
    assert not list(_hits(good, "x.py"))
