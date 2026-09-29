"""Extract all API endpoints from PriceHound backend."""
import os, re

api_dir = r'c:\Users\siddh\Desktop\Sid Project\Python\Antigravity\pricehound\backend\app\api'
for fname in sorted(os.listdir(api_dir)):
    if not fname.endswith('.py') or fname.startswith('__'):
        continue
    filepath = os.path.join(api_dir, fname)
    with open(filepath, 'r', encoding='utf-8', errors='ignore') as f:
        content = f.read()
    routes = re.findall(r'@router\.(get|post|put|delete|patch)\s*\(\s*["\']([^"\']*)["\']', content)
    if routes:
        print(f"\n=== {fname} ===")
        for method, path in routes:
            print(f"  {method.upper():7s} {path}")

# Also check services
svc_dir = r'c:\Users\siddh\Desktop\Sid Project\Python\Antigravity\pricehound\backend\app\services'
print("\n\n========== SERVICES ==========")
for fname in sorted(os.listdir(svc_dir)):
    if fname.endswith('.py') and not fname.startswith('__'):
        print(f"  {fname}")

# Check models
mod_dir = r'c:\Users\siddh\Desktop\Sid Project\Python\Antigravity\pricehound\backend\app\models'
print("\n========== MODELS ==========")
for fname in sorted(os.listdir(mod_dir)):
    if fname.endswith('.py') and not fname.startswith('__'):
        print(f"  {fname}")

# Check frontend pages
fe_dir = r'c:\Users\siddh\Desktop\Sid Project\Python\Antigravity\pricehound\frontend\src\app'
print("\n========== FRONTEND PAGES ==========")
for root, dirs, files in os.walk(fe_dir):
    dirs[:] = [d for d in dirs if d not in ['__pycache__', 'node_modules', '.next']]
    for f in files:
        if f == 'page.tsx':
            rel = os.path.relpath(root, fe_dir)
            print(f"  /{rel}" if rel != '.' else "  /")

# Check frontend components
comp_dir = r'c:\Users\siddh\Desktop\Sid Project\Python\Antigravity\pricehound\frontend\src\components'
print("\n========== FRONTEND COMPONENTS ==========")
if os.path.exists(comp_dir):
    for fname in sorted(os.listdir(comp_dir)):
        if fname.endswith('.tsx') or fname.endswith('.ts'):
            print(f"  {fname}")
