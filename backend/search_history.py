import json

path = r'C:\Users\siddh\.gemini\antigravity\brain\68de1568-e9ea-48ef-98b2-3a58a079d3a2\.system_generated\logs\transcript.jsonl'

print("--- SEARCHING USER INPUTS ---")
with open(path, 'r', encoding='utf-8', errors='ignore') as f:
    for line_idx, line in enumerate(f):
        try:
            d = json.loads(line)
            if d.get('type') == 'USER_INPUT':
                txt = d.get('content', '')
                if any(w in txt.lower() for w in ['image', 'photo', 'picture', 'proxy', 'cdn', 'cors', 'hotlink', 'placeholder']):
                    print(f"Step {d.get('step_index')}: {txt}\n")
        except:
            pass
