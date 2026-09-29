import json
import re

p = r"C:\Users\siddh\.gemini\antigravity\brain\68de1568-e9ea-48ef-98b2-3a58a079d3a2\.system_generated\logs\transcript_full.jsonl"
turns = []
current_turn = None

with open(p, "r", encoding="utf-8") as f:
    for line in f:
        d = json.loads(line)
        t = d.get("type")
        if t == "USER_INPUT":
            if current_turn:
                turns.append(current_turn)
            content = d.get("content", "")
            created_at = d.get("created_at", "")
            current_turn = {"user_prompt": content, "timestamp": created_at, "assistant_replies": [], "tool_actions": []}
        elif t == "PLANNER_RESPONSE" and current_turn:
            content = d.get("content", "")
            if content and content.strip():
                current_turn["assistant_replies"].append(content.strip())
            tool_calls = d.get("tool_calls", [])
            for tc in tool_calls:
                fn = tc.get("function", {})
                name = fn.get("name", "")
                args = fn.get("arguments", {})
                action = args.get("toolAction") or args.get("toolSummary") or name
                current_turn["tool_actions"].append(f"{name}: {action}")

if current_turn:
    turns.append(current_turn)

print(f"Total user turns captured: {len(turns)}")
for i, turn in enumerate(turns[:10]):
    clean_user = re.sub(r"<USER_REQUEST>|\</USER_REQUEST>", "", turn["user_prompt"]).strip()
    print(f"--- Turn {i+1} ({turn['timestamp']}) ---")
    print(f"User: {clean_user[:80]}")
    print(f"Assistant replies count: {len(turn['assistant_replies'])}, Tool calls count: {len(turn['tool_actions'])}")
    if turn["assistant_replies"]:
        print(f"Final reply preview: {turn['assistant_replies'][-1][:100]}...\n")
    else:
        print("No direct text reply (tool sequence only).\n")
