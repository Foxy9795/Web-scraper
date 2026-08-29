import os
import re
import pytest

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_guardrails_no_forbidden_fallbacks_in_codebase():
    """
    Automated CI Guardrail:
    Scans all source files in app/ to guarantee that zero historical
    fabrication signatures or hardcoded product catalogs exist.
    """
    app_dir = os.path.join(BACKEND_DIR, "app")
    assert os.path.exists(app_dir), f"App directory not found: {app_dir}"

    violations = []

    for root, dirs, files in os.walk(app_dir):
        for f in files:
            if f.endswith(".py"):
                filepath = os.path.join(root, f)
                rel_path = os.path.relpath(filepath, BACKEND_DIR)
                
                # Skip audit.py when checking for signature strings since it actively detects them
                is_audit_engine = "audit.py" in rel_path.lower()
                is_image_resolver = "image_resolver.py" in rel_path.lower()

                with open(filepath, "r", encoding="utf-8", errors="ignore") as file:
                    content = file.read()
                    lines = content.split("\n")

                    for idx, line in enumerate(lines):
                        line_num = idx + 1
                        line_stripped = line.strip()

                        # 1. Check for forbidden fake fallback numbers (excluding the audit detector itself)
                        if not is_audit_engine:
                            if "299.99" in line and ("price" in line.lower() or "current" in line.lower()):
                                violations.append(f"{rel_path}:{line_num} -> Contains forbidden fallback price 299.99")
                            if "349.99" in line and ("original_price" in line.lower() or "was_price" in line.lower()):
                                violations.append(f"{rel_path}:{line_num} -> Contains forbidden fallback original price 349.99")
                            if "rating=4.7" in line or "review_count=185" in line:
                                violations.append(f"{rel_path}:{line_num} -> Contains forbidden fake rating/review count")

                        # 2. Check for Unsplash or stock photo URLs (excluding domain blacklist in image_resolver)
                        if not is_image_resolver:
                            if "images.unsplash.com" in line or "unsplash.com" in line:
                                violations.append(f"{rel_path}:{line_num} -> Contains Unsplash stock photo URL")

                        # 3. Check for hardcoded catalog dictionary names
                        if "VERIFIED_STORE_CATALOG" in line or "FALLBACK_EASY_LISTINGS" in line:
                            violations.append(f"{rel_path}:{line_num} -> Contains banned static catalog constant")

                        # 4. Check for product names in parser docstrings or selectors
                        if "stores" in rel_path.lower() and not rel_path.endswith("__init__.py"):
                            if re.search(r'img\[alt\*=["\']Xbox', line, re.IGNORECASE):
                                violations.append(f"{rel_path}:{line_num} -> Overfitted product-specific selector found")

    assert len(violations) == 0, f"Guardrail test failed with {len(violations)} violations:\n" + "\n".join(violations)
