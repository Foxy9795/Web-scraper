"""The browser extension package (Chrome and Edge take the same Manifest V3 zip): valid, complete for the target stores, minimal permissions."""
import json
import struct
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EXT = ROOT / "extension"
MANIFEST = json.loads((EXT / "manifest.json").read_text(encoding="utf-8"))


def test_manifest_v3_with_minimal_permissions():
    assert MANIFEST["manifest_version"] == 3
    assert set(MANIFEST["permissions"]) == {"activeTab", "scripting", "storage", "alarms"}   # alarms: the opt-in 6-hourly refresh
    assert set(MANIFEST["host_permissions"]) == {f"http://{h}:{p}/*" for h in ("127.0.0.1", "localhost") for p in (8010, 8090)}   # the extension itself talks only to the local backend
    assert MANIFEST["background"]["service_worker"] == "background.js"
    assert (EXT / "background.js").exists() and (EXT / "content.js").exists() and (EXT / MANIFEST["action"]["default_popup"]).exists()


def test_content_script_never_runs_on_all_sites():
    matches = MANIFEST["content_scripts"][0]["matches"]
    assert "<all_urls>" not in matches and "*://*/*" not in matches
    assert all(m.startswith("*://*.") and m.endswith("/*") for m in matches)


def test_every_target_store_is_covered():
    matches = set(MANIFEST["content_scripts"][0]["matches"])
    missing = []
    for store in json.loads((ROOT / "docs" / "TARGET_STORES.json").read_text(encoding="utf-8"))["stores"]:
        host = store["domain"].split("/")[0].lower().removeprefix("www.")
        if f"*://*.{host}/*" not in matches:
            missing.append(host)
    assert not missing, f"stores missing from manifest.json (run extension/tools/build_extension.py manifest): {missing[:10]}"


def test_every_registered_store_is_covered():
    """The extension is the route for stores a server cannot read, so it must run on all registered stores, not only the target list."""
    from app.scraper.all_850_stores import ALL_850_STORE_REGISTRY
    matches = set(MANIFEST["content_scripts"][0]["matches"])
    missing = [d for d in ALL_850_STORE_REGISTRY if f"*://*.{d.split(chr(47))[0].lower().removeprefix('www.')}/*" not in matches]
    assert not missing, f"registered stores missing from manifest.json (run extension/tools/build_extension.py manifest): {missing[:10]}"


def test_icons_are_real_pngs_of_the_declared_size():
    for size, rel in MANIFEST["icons"].items():
        data = (EXT / rel).read_bytes()
        assert data[:8] == b"\x89PNG\r\n\x1a\n"
        width, height = struct.unpack(">II", data[16:24])
        assert (width, height) == (int(size), int(size))
    assert set(MANIFEST["action"]["default_icon"].values()) <= set(MANIFEST["icons"].values())


def test_package_contains_everything_the_manifest_references():
    from importlib import util
    spec = util.spec_from_file_location("build_extension", EXT / "tools" / "build_extension.py")
    build = util.module_from_spec(spec)
    spec.loader.exec_module(build)
    target = build.package()
    with zipfile.ZipFile(target) as z:
        names = set(z.namelist())
    assert {"manifest.json", "background.js", "content.js", "popup.html", "popup.js"} <= names
    assert {f"icons/icon{n}.png" for n in (16, 32, 48, 128)} <= names
    assert not any(n.startswith(("tests/", "tools/", "dist/")) for n in names)


def test_every_major_store_is_covered_by_the_extension():
    """The extension is the route for stores that refuse server requests, so every one of the major 50 must be on its list."""
    matches = set(MANIFEST["content_scripts"][0]["matches"])
    major = json.loads((ROOT / "docs" / "MAJOR_50.json").read_text(encoding="utf-8"))["stores"]
    assert len(major) == 50
    assert [d for d in major if f"*://*.{d}/*" not in matches] == []


def test_stores_that_serve_from_another_host_than_their_registry_domain_are_covered():
    """marshall.com (registry: marshallheadphones.com) and asics.co.in (registry: asics.com/in) are where the owner's browser really opens those stores."""
    from app.services.coverage_queue import ALIASES
    matches = set(MANIFEST["content_scripts"][0]["matches"])
    assert "*://*.marshall.com/*" in matches and "*://*.asics.co.in/*" in matches
    covered = lambda host: any(m[len("*://*."):-len("/*")] in (host, *[host.split(".", i)[-1] for i in range(1, host.count(".") + 1)]) for m in matches)   # noqa: E731
    assert [h for h in ALIASES if not covered(h)] == []
