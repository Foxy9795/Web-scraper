"""Builds the folder (and zip) to give to a friend: no data, no database, no keys, no logs, no personal files.

    python share/make_package.py

Result: dist_share/PriceHound-Share/ and dist_share/PriceHound-Share.zip
  PriceHound.exe        the launcher (share/launcher.py, built with PyInstaller)
  README.txt            three plain steps
  backend/              the server (app, migrations, requirements)
  frontend/             the app (source; it is built on the first start)
  extension/            the browser extension (load it unpacked)
"""
import os
import shutil
import subprocess
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "dist_share")
PKG = os.path.join(OUT, "PriceHound-Share")

SKIP_DIRS = {"__pycache__", ".pytest_cache", ".venv", "node_modules", ".next", "data", "data_app", "tests", "dist", "build", "browser_profiles", "browser_tools", ".git"}
SKIP_SUFFIX = (".pyc", ".log", ".db", ".db-wal", ".db-shm", ".bak", ".jsonl", ".zip", ".tsbuildinfo", ".gz")
SKIP_NAMES = {".env", "app_backend.log", "app_frontend.log"}


def copy_tree(src, dst, extra_skip_dirs=()):
    for base, dirs, files in os.walk(src):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS and d not in extra_skip_dirs]
        rel = os.path.relpath(base, src)
        target = dst if rel == "." else os.path.join(dst, rel)
        os.makedirs(target, exist_ok=True)
        for f in files:
            if f in SKIP_NAMES or f.endswith(SKIP_SUFFIX):
                continue
            shutil.copy2(os.path.join(base, f), os.path.join(target, f))


def main():
    if os.path.isdir(PKG):
        shutil.rmtree(PKG)
    os.makedirs(PKG)

    # backend: the app and what it needs to start; nothing that was written by running it
    be_src, be_dst = os.path.join(ROOT, "backend"), os.path.join(PKG, "backend")
    copy_tree(os.path.join(be_src, "app"), os.path.join(be_dst, "app"))
    copy_tree(os.path.join(be_src, "migrations"), os.path.join(be_dst, "migrations"))
    shutil.copy2(os.path.join(be_src, "alembic.ini"), os.path.join(be_dst, "alembic.ini"))
    # the pinned set that is known to install and run (the loose requirements.txt cannot be installed on a clean machine: amazoncaptcha wants pillow<9.6)
    # the EXACT set installed in the working backend environment (the loose requirements.txt cannot be installed on a clean machine, and the older lock file
    # misses packages such as trafilatura): `pip freeze` of backend/.venv, without anything that cannot be installed on Windows or is only for tests
    venv_py = os.path.join(be_src, ".venv", "Scripts", "python.exe")
    frozen = subprocess.run([venv_py, "-m", "pip", "freeze", "--exclude-editable"], capture_output=True, text=True, check=True).stdout.splitlines()
    skip = ("uvloop", "pytest", "ruff", "pip-audit", "mypy", "coverage", "pyinstaller", "altgraph", "pefile", "pywin32-ctypes", "pyinstaller-hooks-contrib")
    keep = [ln for ln in frozen if ln.strip() and not ln.lower().startswith(skip) and " @ " not in ln]
    open(os.path.join(be_dst, "requirements.txt"), "w", encoding="utf-8", newline=chr(10)).write(chr(10).join(keep) + chr(10))
    os.makedirs(os.path.join(be_dst, "scripts"), exist_ok=True)
    shutil.copy2(os.path.join(be_src, "scripts", "install_browsers.py"), os.path.join(be_dst, "scripts", "install_browsers.py"))

    # frontend: source only (it is built on the first start)
    fe_src, fe_dst = os.path.join(ROOT, "frontend"), os.path.join(PKG, "frontend")
    copy_tree(os.path.join(fe_src, "src"), os.path.join(fe_dst, "src"))
    copy_tree(os.path.join(fe_src, "public"), os.path.join(fe_dst, "public"))
    for name in ("package.json", "package-lock.json", "next.config.mjs", "tsconfig.json", "postcss.config.mjs", "tailwind.config.ts", "eslint.config.mjs", "next-env.d.ts"):
        if os.path.exists(os.path.join(fe_src, name)):
            shutil.copy2(os.path.join(fe_src, name), os.path.join(fe_dst, name))

    # extension: no tests, no old zips
    copy_tree(os.path.join(ROOT, "extension"), os.path.join(PKG, "extension"), extra_skip_dirs={"tests", "tools"})

    # the launcher program
    work = os.path.join(OUT, "_build")
    subprocess.check_call([sys.executable, "-m", "PyInstaller", "--onefile", "--console", "--name", "PriceHound", "--distpath", PKG, "--workpath", work,
                           "--specpath", work, os.path.join(ROOT, "share", "launcher.py")])
    shutil.rmtree(work, ignore_errors=True)

    shutil.copy2(os.path.join(ROOT, "share", "README_FRIEND.txt"), os.path.join(PKG, "README.txt"))

    zip_path = os.path.join(OUT, "PriceHound-Share.zip")
    if os.path.exists(zip_path):
        os.remove(zip_path)
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z:
        for base, _dirs, files in os.walk(PKG):
            for f in files:
                full = os.path.join(base, f)
                z.write(full, os.path.join("PriceHound-Share", os.path.relpath(full, PKG)))
    size = os.path.getsize(zip_path) / 1_048_576
    print(f"Built {zip_path} ({size:.1f} MB)")


if __name__ == "__main__":
    main()
