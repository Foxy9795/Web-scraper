"""
AGENTS.md Rule 1 — every third-party import in backend/app must be declared in requirements.txt.

Run from anywhere:  python backend/verify_rule1_deps.py      (exit code 1 when something is undeclared)
Paths are derived from this file's location, so the check always inspects the tree it lives in.
"""
import ast
import re
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parent
REQUIREMENTS = BACKEND / "requirements.txt"
APP_DIR = BACKEND / "app"

# distribution name (normalised) -> top-level import name(s) when they differ
DIST_TO_IMPORTS = {
    "beautifulsoup4": {"bs4"},
    "python-multipart": {"multipart"},
    "pillow": {"PIL"},
    "pyjwt": {"jwt"},
    "pydantic-settings": {"pydantic_settings"},
    "email-validator": {"email_validator"},
    "fake-useragent": {"fake_useragent"},
    "google-auth": {"google"},
    "google-api-python-client": {"googleapiclient"},
    "google-auth-httplib2": {"google_auth_httplib2"},
    "google-auth-oauthlib": {"google_auth_oauthlib"},
    "curl-cffi": {"curl_cffi"},
    "py-moneyed": {"moneyed"},
    "drissionpage": {"DrissionPage"},
    "botasaurus-driver": {"botasaurus_driver"},
    "pydoll-python": {"pydoll"},
    "ultimate-sitemap-parser": {"usp"},
    "selenium-driverless": {"selenium_driverless"},
    "opencv-python": {"cv2"},
    "speechrecognition": {"speech_recognition"},
    "pyyaml": {"yaml"},
    "cdx-toolkit": {"cdx_toolkit"},
    "shopify-spy": {"shopify_spy"},
    "browser-use": {"browser_use"},
    "importlib-metadata": {"importlib_metadata"},
}


def declared_imports() -> set:
    names = set()
    for raw in (REQUIREMENTS.read_text(encoding="utf-8") + "\n" + (BACKEND / "requirements-optional.txt").read_text(encoding="utf-8")).splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        dist = re.split(r"[<>=!~\[;\s]", line, maxsplit=1)[0].lower().replace("_", "-")
        names.add(dist.replace("-", "_"))
        names.update(DIST_TO_IMPORTS.get(dist, set()))
    return names


def imported_top_level_modules() -> dict:
    found = {}
    for path in APP_DIR.rglob("*.py"):
        try:
            tree = ast.parse(path.read_text(encoding="utf-8-sig"), filename=str(path))
        except SyntaxError as exc:
            print(f"[FAIL] cannot parse {path}: {exc}")
            sys.exit(1)
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                roots = [alias.name.split(".")[0] for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                roots = [node.module.split(".")[0]]
            else:
                continue
            for root in roots:
                found.setdefault(root, path.relative_to(BACKEND))
    return found


def main() -> int:
    declared = {d.lower() for d in declared_imports()}
    stdlib = set(sys.stdlib_module_names) | {"__future__"}
    first_party = {"app", "engines", "modules", "parsers", "solvers", "unified_scraper", "tests", "cdx_toolkit", "shopify_spy"}
    missing = {}
    for module, where in sorted(imported_top_level_modules().items()):
        if module in stdlib or module in first_party:
            continue
        if module.lower() not in declared:
            missing[module] = where

    print("=== RULE 1 DEPENDENCY CHECK ===")
    print(f"requirements: {REQUIREMENTS}")
    if missing:
        for module, where in missing.items():
            print(f"[FAIL] '{module}' is imported (first seen in {where}) but not declared in requirements.txt")
        return 1
    print("[PASS] every third-party import in backend/app is declared in requirements.txt")
    return 0


if __name__ == "__main__":
    sys.exit(main())
