"""Shared by the sidecar adapters: they run in the isolated tools environment, fetch ONE url, and print one marked JSON line for the app to read."""
import json
import sys

MARK = "@@PRICEHOUND_RESULT@@"


def emit(html, final_url="", status=0, cookies=None, error=None):
    sys.stdout.write("\n" + MARK + json.dumps({"html": html or "", "final_url": final_url or "", "status": int(status or 0), "cookies": cookies or {}, "error": error}) + "\n")
    sys.stdout.flush()


def arg(name, default=None):
    """--name value from argv."""
    argv = sys.argv[1:]
    return argv[argv.index(name) + 1] if name in argv and argv.index(name) + 1 < len(argv) else default
