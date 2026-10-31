"""
Builds the PriceHound browser extension (Chrome and Microsoft Edge: both are Chromium and take the same Manifest V3 package).

    python extension/tools/build_extension.py manifest   # regenerate content_scripts.matches from docs/TARGET_STORES.json + the stores already listed
    python extension/tools/build_extension.py icons      # write icons/icon16|32|48|128.png (pure Python, no dependencies)
    python extension/tools/build_extension.py package    # dist/pricehound-extension-<version>.zip (load unpacked, Chrome Web Store, Edge Add-ons)
    python extension/tools/build_extension.py all

`manifest.json` stays the ONLY list of stores the extension runs on; this script only keeps it complete for the target list.
"""
import json
import struct
import sys
import zlib
import zipfile
from pathlib import Path

EXT = Path(__file__).resolve().parents[1]
ROOT = EXT.parent
MANIFEST = EXT / "manifest.json"
TARGETS = ROOT / "docs" / "TARGET_STORES.json"
FILES = ["manifest.json", "background.js", "queue_logic.js", "content.js", "dashboard_bridge.js", "popup.html", "popup.js", "README.md"]


def pattern_for(domain: str) -> str:
    host = domain.split("/")[0].lower().removeprefix("www.")
    return f"*://*.{host}/*"


def build_manifest() -> int:
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    existing = list(manifest["content_scripts"][0]["matches"])
    seen = set(existing)
    added = []
    for store in json.loads(TARGETS.read_text(encoding="utf-8"))["stores"]:
        pat = pattern_for(store["domain"])
        if pat not in seen:
            seen.add(pat)
            added.append(pat)
    sys.path.insert(0, str(ROOT / "backend"))   # every registered store, not only the target list: the extension is the route for stores a server cannot read
    from app.scraper.all_850_stores import ALL_850_STORE_REGISTRY
    for domain in ALL_850_STORE_REGISTRY:
        pat = pattern_for(domain)
        if pat not in seen:
            seen.add(pat)
            added.append(pat)
    # Registry stores that really serve from another host (marshall.com for marshallheadphones.com, asics.co.in for asics.com/in): the same alias table
    # the owner-browser queue uses, so a page the person opens there is covered. A host under an already listed domain (shop.mango.com) needs nothing.
    from app.services.coverage_queue import ALIASES
    listed = {m[len("*://*."):-len("/*")] for m in seen}
    for host in sorted(ALIASES):
        if not any(host == base or host.endswith("." + base) for base in listed):
            pat = pattern_for(host)
            seen.add(pat)
            added.append(pat)
    manifest["content_scripts"][0]["matches"] = existing + sorted(added)
    manifest["minimum_chrome_version"] = "110"           # Edge reports the Chromium version too (Edge 110+)
    manifest["icons"] = {str(n): f"icons/icon{n}.png" for n in (16, 32, 48, 128)}
    manifest["action"]["default_icon"] = {str(n): f"icons/icon{n}.png" for n in (16, 32, 48)}
    MANIFEST.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"manifest: {len(manifest['content_scripts'][0]['matches'])} store patterns ({len(added)} added)")
    return len(added)


# ── icons: a rounded sky-blue badge with a white "P" built from a bar and a bowl, rendered per size ─────────────────
def _icon_pixels(size: int):
    accent, white = (14, 165, 233), (255, 255, 255)
    radius = size * 0.22
    pixels = []
    for y in range(size):
        row = []
        for x in range(size):
            px, py = (x + 0.5) / size, (y + 0.5) / size
            # rounded square mask (anti-aliased by supersampling 3x3)
            hits = inside = 0
            for sy in (0.17, 0.5, 0.83):
                for sx in (0.17, 0.5, 0.83):
                    fx, fy = (x + sx) / size, (y + sy) / size
                    cx = min(max(fx, radius / size), 1 - radius / size)
                    cy = min(max(fy, radius / size), 1 - radius / size)
                    if (fx - cx) ** 2 + (fy - cy) ** 2 <= (radius / size) ** 2:
                        inside += 1
                        # the letter: stem + bowl (ring), in unit coordinates
                        stem = 0.30 <= fx <= 0.42 and 0.22 <= fy <= 0.80
                        bx, by, ro, ri = 0.50, 0.40, 0.20, 0.09
                        d = ((fx - bx) ** 2 + (fy - by) ** 2) ** 0.5
                        bowl = ri <= d <= ro and fx >= 0.42
                        bar = 0.38 <= fx <= 0.52 and (0.20 <= fy <= 0.29 or 0.51 <= fy <= 0.60)
                        if stem or bowl or bar:
                            hits += 1
            if inside == 0:
                row.append((0, 0, 0, 0))
            else:
                mix = hits / inside
                col = tuple(round(accent[i] * (1 - mix) + white[i] * mix) for i in range(3))
                row.append((*col, round(255 * inside / 9)))
        pixels.append(row)
    return pixels


def _png(size: int) -> bytes:
    raw = b"".join(b"\x00" + b"".join(bytes(p) for p in row) for row in _icon_pixels(size))

    def chunk(kind: bytes, data: bytes) -> bytes:
        body = kind + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF)

    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b"")


def build_icons() -> None:
    (EXT / "icons").mkdir(exist_ok=True)
    for size in (16, 32, 48, 128):
        (EXT / "icons" / f"icon{size}.png").write_bytes(_png(size))
    print("icons: 16, 32, 48, 128")


def package() -> Path:
    version = json.loads(MANIFEST.read_text(encoding="utf-8"))["version"]
    dist = EXT / "dist"
    dist.mkdir(exist_ok=True)
    target = dist / f"pricehound-extension-{version}.zip"
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as z:
        for name in FILES:
            z.write(EXT / name, name)
        for icon in sorted((EXT / "icons").glob("*.png")):
            z.write(icon, f"icons/{icon.name}")
    print(f"package: {target} ({target.stat().st_size // 1024} KB)")
    return target


def build_tracked() -> Path:
    """A LIGHT copy of the extension for fast reloads: only the stores that have a tracked listing in the live database, plus the must-cover list (docs/MAJOR_50.json).
    The full extension lists every registered store (2,049 patterns) and Edge can freeze for about a minute when it is reloaded; this copy is about 100 patterns.
    It is written to extension/dist/tracked-only/ (load THAT folder unpacked). A store you start tracking later needs `python extension/tools/build_extension.py tracked` again."""
    import shutil
    import sqlite3
    domains = set()
    db = ROOT / "backend" / "pricehound.db"
    if db.exists():
        con = sqlite3.connect(f"file:{db.as_posix()}?mode=ro", uri=True)
        try:
            domains |= {r[0] for r in con.execute("select distinct s.domain from store_products sp join stores s on s.id = sp.store_id") if r[0]}
        finally:
            con.close()
    major = ROOT / "docs" / "MAJOR_50.json"
    if major.exists():
        data = json.loads(major.read_text(encoding="utf-8"))
        rows = data.get("stores", data) if isinstance(data, dict) else data
        for row in rows:
            dom = row.get("domain") if isinstance(row, dict) else row
            if isinstance(dom, str) and dom:
                domains.add(dom)
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    manifest["content_scripts"][0]["matches"] = sorted({pattern_for(d) for d in domains})
    manifest["name"] = manifest["name"] + " (tracked stores)"
    out = EXT / "dist" / "tracked-only"
    if out.exists():
        shutil.rmtree(out)
    (out / "icons").mkdir(parents=True)
    for name in FILES:
        if name != "manifest.json" and (EXT / name).exists():
            shutil.copyfile(EXT / name, out / name)
    for icon in sorted((EXT / "icons").glob("*.png")):
        shutil.copyfile(icon, out / "icons" / icon.name)
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"tracked-only: {len(manifest['content_scripts'][0]['matches'])} store patterns -> {out}")
    return out


if __name__ == "__main__":
    step = sys.argv[1] if len(sys.argv) > 1 else "all"
    if step in ("manifest", "all"):
        build_manifest()
    if step in ("icons", "all"):
        build_icons()
    if step in ("package", "all"):
        package()
    if step == "tracked":
        build_tracked()
