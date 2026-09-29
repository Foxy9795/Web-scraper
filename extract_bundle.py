import re
import os

with open('emergent_bundle.js', 'r', encoding='utf-8', errors='ignore') as f:
    content = f.read()

# Split by /***/ "./src/
parts = content.split('/***/ "./src/')
print(f'Found {len(parts) - 1} parts in ./src/')

os.makedirs('extracted_emergent', exist_ok=True)

for p in parts[1:]:
    # First line has the path
    first_quote = p.find('"')
    if first_quote == -1:
        continue
    file_path = p[:first_quote]
    # The module content is until the next module ending or closing
    # Usually ending with \n/***/
    end_idx = p.find('\n/***/')
    chunk = p if end_idx == -1 else p[:end_idx]
    
    out_file = os.path.join('extracted_emergent', file_path.replace('/', os.sep))
    os.makedirs(os.path.dirname(out_file), exist_ok=True)
    with open(out_file, 'w', encoding='utf-8') as out:
        out.write(chunk)
    print(f'Wrote: {file_path} ({len(chunk)} bytes)')
