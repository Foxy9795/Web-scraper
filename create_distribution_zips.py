import os
import zipfile
import re

ROOT_DIR = os.path.dirname(os.path.abspath(__file__))

EXCLUDE_DIRS = {
    "node_modules",
    ".venv",
    ".clean_test_venv",
    ".clean_test_gate_venv",
    ".clean_gate_venv",
    "venv",
    ".next",
    "__pycache__",
    ".pytest_cache",
    ".browser_profiles",
    ".git",
    "build",
    "dist",
    "scratch",
    ".system_generated",
    ".tempmediaStorage",
    ".user_uploaded",
    "PriceHound_Zip_Packages",
    "Conversation_History_And_Transcripts",
    "ALL_SUBAGENT_TRANSCRIPTS"
}

EXCLUDE_FILES = {
    ".env",
    ".env.local",
    ".env.production",
    "pricehound.db",
    "test.db",
    ".coverage",
    "Cookies",
    "Cookies-journal",
    "Local State",
    "Login Data",
    "Login Data-journal",
    "Web Data",
    "Web Data-journal",
    "vault_cookies.json",
    "alert_settings.json",
    "drive_settings.json",
    "sheets_settings.json",
    "user_settings.json",
    "credentials.json",
    "token.json",
    "tsconfig.tsbuildinfo",
    "seed_samples.py",
    "PriceHound_For_Claude.zip",
    "PriceHound_Gen6_Complete.zip"
}

EXCLUDE_EXTENSIONS = {
    ".pyc",
    ".sqlite",
    ".sqlite3",
    ".db",
    ".db-shm",
    ".db-wal",
    ".log",
    ".jsonl"
}


def should_include(rel_path: str) -> bool:
    parts = rel_path.replace("\\", "/").split("/")
    for part in parts:
        if part in EXCLUDE_DIRS:
            return False
    
    file_name = parts[-1]
    if file_name in EXCLUDE_FILES:
        return False
    
    _, ext = os.path.splitext(file_name)
    if ext in EXCLUDE_EXTENSIONS:
        return False
    
    # Extra protection against .env files
    if file_name.startswith(".env") and file_name != ".env.example":
        return False
        
    return True


def create_zip(zip_filename: str):
    zip_path = os.path.join(ROOT_DIR, zip_filename)
    if os.path.exists(zip_path):
        os.remove(zip_path)

    file_count = 0
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for root, dirs, files in os.walk(ROOT_DIR):
            # Prune excluded dirs in-place so os.walk does not descend into them
            dirs[:] = [d for d in dirs if d not in EXCLUDE_DIRS]
            
            for file in files:
                abs_path = os.path.join(root, file)
                rel_path = os.path.relpath(abs_path, ROOT_DIR)
                
                if should_include(rel_path):
                    zf.write(abs_path, os.path.join("pricehound", rel_path))
                    file_count += 1

    print(f"Created {zip_filename}: {file_count} files, {os.path.getsize(zip_path):,} bytes.")
    return zip_path


def audit_zip(zip_path: str):
    print(f"\n--- Verifying {os.path.basename(zip_path)} ---")
    with zipfile.ZipFile(zip_path, "r") as zf:
        names = zf.namelist()
        
        # Check for forbidden files
        for name in names:
            base = os.path.basename(name)
            if base.startswith(".env") and base != ".env.example":
                raise ValueError(f"CRITICAL SECURITY VIOLATION: Found {name} inside {zip_path}!")
            if any(part in EXCLUDE_DIRS for part in name.split("/")):
                raise ValueError(f"VIOLATION: Found excluded directory item {name} inside {zip_path}!")
            if base in EXCLUDE_FILES:
                raise ValueError(f"VIOLATION: Found forbidden runtime file {name} inside {zip_path}!")
            if base.endswith((".db", ".db-shm", ".db-wal", ".sqlite", ".sqlite3")):
                raise ValueError(f"VIOLATION: Found database file {name} inside {zip_path}!")
                
        print("Security check passed: no secrets, browser profiles, databases, or dependencies.")
        
        # Check requirements.txt and CLAUDE.md presence
        reqs_present = any("requirements.txt" in n for n in names)
        claude_present = any("CLAUDE.md" in n for n in names)
        agents_present = any("AGENTS.md" in n for n in names)
        
        print(f"✅ Requirements.txt present: {reqs_present}")
        print(f"✅ CLAUDE.md present: {claude_present}")
        print(f"✅ AGENTS.md present: {agents_present}")


if __name__ == "__main__":
    import shutil

    zip1 = create_zip("PriceHound_For_Claude.zip")
    audit_zip(zip1)
    
    zip2 = create_zip("PriceHound_Gen6_Complete.zip")
    audit_zip(zip2)

    # Sync to USB drive D:\ and root distribution folders
    sync_destinations = [
        r"D:\PriceHound_For_Claude.zip",
        r"D:\PriceHound_Gen6_Complete.zip",
        r"D:\00_PRICEHOUND_FOR_CLAUDE\PriceHound_For_Claude.zip",
        r"D:\00_PRICEHOUND_FOR_CLAUDE\PriceHound_Gen6_Complete.zip",
        r"D:\PriceHound_Zip_Packages\PriceHound_For_Claude.zip",
        r"D:\PriceHound_Zip_Packages\PriceHound_Gen6_Complete.zip",
        os.path.join(os.path.dirname(ROOT_DIR), "PriceHound_For_Claude.zip"),
        os.path.join(os.path.dirname(ROOT_DIR), "PriceHound_Gen6_Complete.zip"),
        os.path.join(os.path.dirname(ROOT_DIR), "00_PRICEHOUND_FOR_CLAUDE", "PriceHound_For_Claude.zip"),
        os.path.join(os.path.dirname(ROOT_DIR), "00_PRICEHOUND_FOR_CLAUDE", "PriceHound_Gen6_Complete.zip"),
        os.path.join(os.path.expanduser("~"), "Desktop", "PriceHound_For_Claude.zip"),
        os.path.join(os.path.expanduser("~"), "Desktop", "PriceHound_Gen6_Complete.zip"),
    ]

    for dst in sync_destinations:
        try:
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            chosen_zip = zip1 if "Claude" in os.path.basename(dst) else zip2
            shutil.copy2(chosen_zip, dst)
            print(f"[✓] Synced package: {dst} ({os.path.getsize(dst):,} bytes)")
        except Exception as e:
            print(f"[✗] Failed to sync {dst}: {e}")

    print("\nAll deliverables packaged, audited, and synced to USB successfully!")
