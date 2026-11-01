"""Secrets must not reach the log: a webhook URL carries a token (Discord, Slack), so only its host may be logged."""
import re
from pathlib import Path

APP = Path(__file__).resolve().parents[1] / "app"
SECRET_IN_LOG = re.compile(r"logger\.\w+\(.*\{\s*(webhook_url|user\.webhook_url|api_key|secret_key|password|access_token|refresh_token)\b[^}]*\}", re.I)


def test_no_logger_call_prints_a_webhook_url_or_a_secret():
    hits = []
    for path in APP.rglob("*.py"):
        if "antigravity_port" in path.parts:
            continue
        for number, line in enumerate(path.read_text(encoding="utf-8", errors="ignore").splitlines(), 1):
            m = SECRET_IN_LOG.search(line)
            if m and "hostname" not in line:
                hits.append(f"{path.relative_to(APP)}:{number}: {line.strip()[:120]}")
    assert not hits, "secrets in log lines:\n" + "\n".join(hits)
