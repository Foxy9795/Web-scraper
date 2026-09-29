# 🚀 PriceHound Gen 6 — Master Setup, Execution & Context Guide

Welcome to the **PriceHound Gen 6** portable package. Everything you need to run, understand, inspect, or feed this project into an AI model (Claude Opus 4/5, Claude 3.5 Sonnet, Fable 5, or GPT-4o) is included on this USB drive.

---

## 📂 What Is On This USB Drive

```
D:\ (USB Root)
│
├── 00_START_HERE_HOW_TO_RUN.md          <-- [YOU ARE HERE] Master setup & running guide
├── 1_CLICK_INSTALL_AND_RUN.bat          <-- Windows 1-click launcher
├── CLAUDE_OPUS_FABLE5_HANDOVER_GUIDE.md <-- Deep technical & architectural briefing
├── CLAUDE_OPUS_PROMPT_COPY_PASTE.txt    <-- Ready-to-use prompt to paste into Claude/Opus
│
├── PriceHound_Codebase/                 <-- Complete clean source tree (287 files)
│   ├── backend/                         # FastAPI + SQLAlchemy Async + Scraper Cascade
│   ├── frontend/                        # Next.js 14 App Router + Tailwind CSS
│   ├── extension/                       # Chrome Extension (Manifest V3)
│   ├── desktop/                         # PyWebview + Tkinter Native Desktop Client
│   ├── requirements.txt                 # Pinned Python dependencies
│   ├── package.json                     # Frontend dependencies
│   └── run.py                           # Unified backend launcher
│
├── PriceHound_Zip_Packages/             <-- Standalone zip archives for AI upload
│   ├── PriceHound_For_Claude.zip        # Curated 42 MB zip for instant Claude/Opus chat upload
│   └── PriceHound_Gen6_Complete.zip     # Full 42 MB production deliverable
│
└── Conversation_History_And_Transcripts/<-- Full multi-session history & audit logs
    ├── CONVERSATION_READABLE_LOG.md     # 512 KB: 420-turn human-readable dialog log
    ├── CURRENT_SESSION_transcript_full.jsonl # 17.48 MB: Complete raw telemetry transcript
    ├── CURRENT_SESSION_transcript.jsonl # 12.84 MB: Compact token-efficient JSONL log
    └── ALL_SUBAGENT_TRANSCRIPTS/        # Transcripts from all specialized audit subagents
```

---

## ⚡ 1. How to Run PriceHound (Step-by-Step)

### Option A: 1-Click Launch on Windows
Double-click `1_CLICK_INSTALL_AND_RUN.bat` on the root of this USB drive. It will:
1. Verify Python 3.10+ and Node.js 18+.
2. Set up the virtual environment and install backend dependencies.
3. Install frontend dependencies.
4. Launch both servers automatically in separate console windows.

---

### Option B: Manual Terminal Execution (Windows / macOS / Linux)

#### 1. Start the Backend (FastAPI + Scraper Cascade)
```bash
# Navigate to the backend folder
cd PriceHound_Codebase/backend

# Create virtual environment (if not already created)
python -m venv .venv

# Activate virtual environment:
# Windows (PowerShell):
.\.venv\Scripts\Activate.ps1
# Windows (cmd):
.\.venv\Scripts\activate.bat
# macOS / Linux:
source .venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Start the server
python run.py
```
- **Backend API & Swagger Docs**: [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)
- **Health Check**: [http://127.0.0.1:8000/health](http://127.0.0.1:8000/health)

---

#### 2. Start the Frontend (Next.js 14 Dashboard)
```bash
# Open a new terminal and navigate to frontend
cd PriceHound_Codebase/frontend

# Install dependencies
npm install

# Start development server
npm run dev
```
- **Web App Dashboard**: [http://localhost:3000](http://localhost:3000)
- **Product Groups & Project Bundles**: [http://localhost:3000/groups](http://localhost:3000/groups)
- **Store Pricing Matrix**: [http://localhost:3000/stores](http://localhost:3000/stores)

---

#### 3. Load the Chrome Extension (1-Click Tab Ingest)
1. Open Google Chrome or Brave and go to `chrome://extensions/`.
2. Toggle on **"Developer mode"** in the top-right corner.
3. Click **"Load unpacked"**.
4. Select the `PriceHound_Codebase/extension/` folder from this USB drive.
5. The PriceHound extension icon will appear in your browser toolbar! When visiting Amazon, Newegg, Nike, or Best Buy, click **"Track In PriceHound"** to ingest the live rendered page directly into your backend.

---

#### 4. Run the Full Test Suite
```bash
cd PriceHound_Codebase/backend
pytest tests/
```
- **Current Status**: **202/202 passed (100% green)** across all unit, integration, fixture regression, and scraper tests.

---

## 🤖 2. How to Feed this Context to Claude Opus / Fable 5

If you are using another laptop with access to **Claude Opus / Fable 5**:

1. **Upload the Codebase**:
   - In your AI chat window, attach the file `PriceHound_Zip_Packages/PriceHound_For_Claude.zip`.
2. **Provide the Context & History**:
   - Open `CLAUDE_OPUS_PROMPT_COPY_PASTE.txt` from this USB drive.
   - Copy the entire text and paste it into your prompt to Claude / Opus.
   - (Optional) You can also attach `Conversation_History_And_Transcripts/CONVERSATION_READABLE_LOG.md` if you want Claude to read the entire prior conversation.

---

## 🧠 3. Project Architecture Summary

- **FastAPI Backend (`backend/app/`)**:
  - `models/`: SQLAlchemy 2.0 async models (`Product`, `Store`, `StoreProduct`, `PriceHistory`, `PriceAlert`, `ProductGroup`, `ProductGroupItem`).
  - `scraper/`: 5-layer adaptive scraper cascade (Layer 1: httpx, Layer 2: curl_cffi TLS Chrome impersonation, Layer 3: Framework state hydration & Edge Reader, Layer 4: Playwright stealth, Layer 5: Chrome Extension Ingestion).
  - `services/`: `bundle_optimizer.py` (multi-store split cart vs single-store convenience basket optimizer), `cross_store_discovery.py` (entity matching & cross-store search), `currency.py` (real-time FX rates), `notifications.py` (price alerts).
- **Next.js Frontend (`frontend/src/`)**:
  - True Black OLED dark theme (`#000000` / `#09090b` / `#27272a`).
  - Interactive Chart.js price history with zoom/pan and all-time low badges.
  - Project bundles & smart collections at `/groups`.
- **Database**:
  - SQLite with WAL (Write-Ahead Logging) and `PRAGMA synchronous = NORMAL`, zero locking issues, fully async via `aiosqlite`.
