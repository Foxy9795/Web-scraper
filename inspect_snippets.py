with open('emergent_bundle.js', 'r', encoding='utf-8', errors='ignore') as f:
    content = f.read()

import re
matches = [m.start() for m in re.finditer(r'\./src/components/pricehound/', content)]
print(f'Total matches: {len(matches)}')
for idx in matches[:5]:
    start = max(0, idx - 100)
    end = min(len(content), idx + 200)
    print("--- SNIPPET ---")
    print(repr(content[start:end]))
