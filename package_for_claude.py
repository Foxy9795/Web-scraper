import os
import sys
import zipfile
import fnmatch
from pathlib import Path

# Paths
REPO_ROOT = Path(r"c:\Users\siddh\Desktop\Sid Project\Python\Antigravity\pricehound").resolve()
OUTPUT_DIR = Path(r"c:\Users\siddh\Desktop\Sid Project\Python\Antigravity\PriceHound_Claude_Review").resolve()
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
ZIP_PATH = OUTPUT_DIR / "PriceHound_Claude_Review.zip"

# Strict exclusion list
EXCLUDE_DIRS = {
    ".git",
    ".venv",
    "venv",
    "env",
    "node_modules",
    ".next",
    "__pycache__",
    ".pytest_cache",
    ".cache",
    ".turbo",
    "coverage",
    "htmlcov",
    "scratch",
    ".browser_profiles",
    ".idea",
    ".vscode",
    "Conversation_History_And_Transcripts",
    "PriceHound_Claude_Review",
    "PriceHound_Zip_Packages",
}

EXCLUDE_FILE_PATTERNS = [
    ".env",
    ".env.*",
    ".env.local",
    ".env.development.local",
    ".env.test.local",
    ".env.production.local",
    "*.pyc",
    "*.pyo",
    "*.pyd",
    "*.db-shm",
    "*.db-wal",
    "*.log",
    "*.tmp",
    "*.zip",
    "Thumbs.db",
    ".DS_Store",
]

# Explicit allowed exception: .env.example files
ALLOWED_ENV_EXCEPTIONS = {".env.example", "backend/.env.example"}


def should_exclude(rel_path_str: str) -> bool:
    parts = Path(rel_path_str).parts
    for p in parts:
        if p in EXCLUDE_DIRS:
            return True

    filename = Path(rel_path_str).name
    # Check .env exceptions
    if filename.endswith(".env.example"):
        return False

    # Check .env rejection
    if filename == ".env" or filename.startswith(".env."):
        return True

    for pattern in EXCLUDE_FILE_PATTERNS:
        if fnmatch.fnmatch(filename, pattern):
            return True

    return False


def build_zip():
    print(f"Packaging {REPO_ROOT} -> {ZIP_PATH}")
    added_count = 0
    total_uncompressed_bytes = 0

    if ZIP_PATH.exists():
        ZIP_PATH.unlink()

    with zipfile.ZipFile(ZIP_PATH, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for root, dirs, files in os.walk(REPO_ROOT):
            # Prune excluded directories in-place for speed
            dirs[:] = [d for d in dirs if d not in EXCLUDE_DIRS]

            for file in files:
                abs_path = Path(root) / file
                rel_path = abs_path.relative_to(REPO_ROOT)
                rel_str = str(rel_path).replace("\\", "/")

                if should_exclude(rel_str):
                    continue

                zf.write(abs_path, arcname=rel_str)
                added_count += 1
                total_uncompressed_bytes += abs_path.stat().st_size

    # Verification Pass
    print("\n--- Verifying Archive Integrity & Secrets Exclusions ---")
    with zipfile.ZipFile(ZIP_PATH, "r") as zf:
        namelist = zf.namelist()
        print(f"Total files in archive: {len(namelist)}")
        print(f"Uncompressed payload: {total_uncompressed_bytes / (1024*1024):.2f} MB")
        print(f"Compressed archive size: {ZIP_PATH.stat().st_size / (1024*1024):.2f} MB")

        leaked_secrets = []
        for name in namelist:
            fname = Path(name).name
            if (fname == ".env" or fname.startswith(".env.")) and not fname.endswith(".env.example"):
                leaked_secrets.append(name)
            for excl in EXCLUDE_DIRS:
                if f"/{excl}/" in f"/{name}/" or name.startswith(f"{excl}/"):
                    leaked_secrets.append(f"Directory leak: {name}")

        if leaked_secrets:
            print("\n❌ CRITICAL SECURITY AUDIT FAILURE - SECRETS FOUND:")
            for s in leaked_secrets:
                print(f"  - {s}")
            ZIP_PATH.unlink()
            sys.exit(1)
        else:
            print("✅ ZERO SECRETS LEAKED: .env files and prohibited cache/venv dirs completely absent.")
            print(f"✅ Archive ready at: {ZIP_PATH}")


if __name__ == "__main__":
    build_zip()
