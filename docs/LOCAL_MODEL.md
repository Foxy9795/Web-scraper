# Local small model for the deal check (optional, free)

PriceHound can explain a deal with a small language model that runs **on this computer** through [Ollama](https://ollama.com). Nothing is sent to anyone, there is no daily limit, and
it costs nothing.

1. Install Ollama for Windows from ollama.com.
2. In a terminal: `ollama pull qwen2.5:3b` (about 2 GB). Any small instruct model works; set `OLLAMA_MODEL` in `backend/.env` to use another.
3. Leave Ollama running (it starts with Windows). PriceHound finds it at `http://127.0.0.1:11434`.
4. On a product page, press **Explain this deal (AI)**.

What it may and may not do:

- It only writes words around figures PriceHound already holds (current price, list price, lowest and highest recorded, store count, number and span of readings).
- If its answer quotes a price or percentage that is not in those figures, the answer is **thrown away** and the built-in rules answer instead (the page says so).
- With fewer than 3 readings spread over 7 days it cannot say "buy now", "fake discount" or "all-time low": the evidence rule applies to it exactly as to Gemini.
- If Ollama is not running or the model is not installed, the built-in rules answer and the message says which command to run.

Settings (`backend/.env`): `ENABLE_LOCAL_SLM=true`, `OLLAMA_URL=http://127.0.0.1:11434` (must be this computer), `OLLAMA_MODEL=qwen2.5:3b`.
