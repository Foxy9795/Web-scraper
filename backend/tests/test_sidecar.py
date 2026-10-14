"""The sidecar runner: one adapter script per tool in another interpreter, one marked JSON line back, hard timeout, no shell, no secrets passed on."""
import sys

import pytest

from app.scraper import binary_tools, sidecar
from app.scraper.browser_tools import ToolResult

GOOD = '''
import json, os, sys
print("noise before")
print("@@PRICEHOUND_RESULT@@" + json.dumps({"html": "<html>" + sys.argv[sys.argv.index("--url") + 1] + "</html>", "final_url": "https://shop.example/final", "status": 200, "cookies": {"k": "v"}, "error": None}))
'''
FAIL = '''
import json
print("@@PRICEHOUND_RESULT@@" + json.dumps({"html": "", "final_url": "", "status": 0, "cookies": {}, "error": "ValueError: boom"}))
'''
SILENT = "print('no marker at all')"
SLOW = "import time; time.sleep(30)"
ENVCHECK = '''
import json, os
print("@@PRICEHOUND_RESULT@@" + json.dumps({"html": "|".join(sorted(k for k in os.environ if "KEY" in k or "TOKEN" in k or "SECRET" in k)) or "clean", "final_url": "", "status": 200, "cookies": {}, "error": None}))
'''


@pytest.fixture
def stub_tool(tmp_path, monkeypatch):
    def make(code: str) -> None:
        (tmp_path / "stub.py").write_text(code, encoding="utf-8")
        monkeypatch.setattr(sidecar, "TOOLS", {"stub": ("stub.py", ())})
        monkeypatch.setattr(sidecar, "SCRIPTS_DIR", tmp_path)
        monkeypatch.setattr(sidecar, "tools_python", lambda: sys.executable)
    return make


@pytest.mark.asyncio
async def test_a_result_line_becomes_a_tool_result_and_the_url_travels_as_an_argument(stub_tool):
    stub_tool(GOOD)
    res = await sidecar.run("stub", "https://shop.example/p/1", None)
    assert isinstance(res, ToolResult) and res.html == "<html>https://shop.example/p/1</html>"
    assert res.final_url == "https://shop.example/final" and res.cookies == {"k": "v"}


@pytest.mark.asyncio
async def test_an_adapter_error_without_html_is_raised_for_the_cascade_to_log(stub_tool):
    stub_tool(FAIL)
    with pytest.raises(RuntimeError, match="boom"):
        await sidecar.run("stub", "https://shop.example/p/1", None)


@pytest.mark.asyncio
async def test_no_result_marker_is_an_error(stub_tool):
    stub_tool(SILENT)
    with pytest.raises(RuntimeError, match="no result"):
        await sidecar.run("stub", "https://shop.example/p/1", None)


@pytest.mark.asyncio
async def test_a_hanging_adapter_is_killed_at_the_timeout(stub_tool):
    stub_tool(SLOW)
    with pytest.raises(Exception) as err:
        await sidecar.run("stub", "https://shop.example/p/1", None, timeout=1.0)
    assert "timed out" in str(err.value)


@pytest.mark.asyncio
async def test_the_child_does_not_inherit_secrets_from_the_environment(stub_tool, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "super-secret")
    monkeypatch.setenv("SOME_TOKEN", "super-secret")
    stub_tool(ENVCHECK)
    res = await sidecar.run("stub", "https://shop.example/p/1", None)
    assert res.html == "clean"


def test_run_blocking_caps_output_and_names_the_timeout():
    big = binary_tools.run_blocking([sys.executable, "-c", "print('x' * 20_000_000)"], 30)
    assert len(big) <= binary_tools._MAX_OUTPUT
    with pytest.raises(Exception, match="timed out"):
        binary_tools.run_blocking([sys.executable, "-c", "import time; time.sleep(30)"], 0.5)


@pytest.mark.asyncio
async def test_the_http_status_of_a_tool_travels_with_its_result(stub_tool):
    stub_tool('''
import json
print("@@PRICEHOUND_RESULT@@" + json.dumps({"html": "<html>denied</html>", "final_url": "https://shop.example/x", "status": 403, "cookies": {}, "error": None}))
''')
    res = await sidecar.run("stub", "https://shop.example/x", None)
    assert res.status == 403


def test_child_processes_get_an_allowlisted_environment(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "super-secret")
    out = binary_tools.run_blocking([sys.executable, "-c", "import os; print(sorted(k for k in os.environ if 'KEY' in k or 'SECRET' in k) or 'clean')"], 30)
    assert b"clean" in out
