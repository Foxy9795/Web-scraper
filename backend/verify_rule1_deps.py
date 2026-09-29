"""Verify that all third-party imports in backend/app are documented in requirements.txt (Rule 1)."""
import os
import ast
import sys
import pkgutil

req_path = r'c:\Users\siddh\Desktop\Sid Project\Python\Antigravity\pricehound\backend\requirements.txt'
app_dir = r'c:\Users\siddh\Desktop\Sid Project\Python\Antigravity\pricehound\backend\app'

# Parse requirements.txt
req_packages = set()
with open(req_path, 'r', encoding='utf-8') as f:
    for line in f:
        line = line.strip()
        if not line or line.startswith('#'):
            continue
        # Extract package name before any >=, ==, [, ;, etc.
        pkg = line.split('>=')[0].split('==')[0].split('<=')[0].split('[')[0].split(';')[0].strip().lower().replace('-', '_')
        req_packages.add(pkg)

# Common mappings between package name and import name
PKG_IMPORT_MAP = {
    'beautifulsoup4': 'bs4',
    'python_jose': 'jose',
    'python_multipart': 'multipart',
    'pillow': 'pil',
    'curl_cffi': 'curl_cffi',
    'pyjwt': 'jwt',
    'pydantic_settings': 'pydantic_settings',
    'email_validator': 'email_validator',
    'fake_useragent': 'fake_useragent',
    'google_auth': 'google',
    'google_api_python_client': 'googleapiclient',
}
mapped_reqs = set(req_packages)
for k, v in PKG_IMPORT_MAP.items():
    if k in req_packages:
        mapped_reqs.add(v)

stdlib_names = set(sys.builtin_module_names)
for mod in pkgutil.iter_modules():
    if not mod.module_finder or 'site-packages' not in getattr(mod.module_finder, 'path', ''):
        stdlib_names.add(mod.name.lower())

# Also add common stdlib modules that might not be detected above
stdlib_names.update({
    'asyncio', 'logging', 'random', 're', 'json', 'time', 'urllib', 'typing', 'datetime',
    'os', 'sys', 'pathlib', 'math', 'hashlib', 'hmac', 'uuid', 'collections', 'itertools',
    'functools', 'contextlib', 'dataclasses', 'enum', 'copy', 'io', 'tempfile', 'shutil',
    'traceback', 'warnings', 'unittest', 'inspect', 'socket', 'ssl', 'base64', 'email',
    'sqlite3', 'csv', 'secrets', 'types', 'weakref', 'abc', 'queue', 'threading', 'concurrent',
    'xml', 'html', 'http', 'ipaddress', 'platform', 'gc', 'statistics', 'bisect', 'heapq',
    'selectors', 'signal', 'operator', 'pprint', 'string', 'struct', 'difflib'
})

# Scan all python files in backend/app
missing_deps = set()
all_external_imports = set()

for root, _, files in os.walk(app_dir):
    for f in files:
        if f.endswith('.py'):
            filepath = os.path.join(root, f)
            with open(filepath, 'r', encoding='utf-8') as pyf:
                try:
                    tree = ast.parse(pyf.read(), filename=filepath)
                except Exception as e:
                    print(f"Error parsing {filepath}: {e}")
                    continue
                
                for node in ast.walk(tree):
                    top_name = None
                    if isinstance(node, ast.Import):
                        for alias in node.names:
                            top_name = alias.name.split('.')[0].lower()
                    elif isinstance(node, ast.ImportFrom):
                        if node.level == 0 and node.module:
                            top_name = node.module.split('.')[0].lower()
                    
                    if top_name:
                        if top_name in ('app', 'tests', '__future__'):
                            continue
                        if top_name in stdlib_names:
                            continue
                        all_external_imports.add((top_name, os.path.relpath(filepath, app_dir)))
                        if top_name not in mapped_reqs and top_name.replace('_', '-') not in req_packages:
                            missing_deps.add((top_name, os.path.relpath(filepath, app_dir)))

print("=== RULE 1 DEPENDENCY CHECK ===")
print(f"Total distinct external imports in backend/app: {len(set(t[0] for t in all_external_imports))}")
print(f"External import names found: {sorted(list(set(t[0] for t in all_external_imports)))}")
if missing_deps:
    print(f"\n[ALERT] Found missing dependencies not in requirements.txt:")
    for dep, file in sorted(missing_deps):
        print(f"  {dep} in {file}")
else:
    print("\n[PASS] All imports in backend/app are documented in requirements.txt!")
