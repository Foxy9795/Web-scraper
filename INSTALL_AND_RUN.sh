#!/usr/bin/env bash
set -e

DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" >/dev/null 2>&1 && pwd )"
cd "$DIR"

echo "=============================================================================="
echo "  🐕 Welcome to PriceHound Gen 6 — Autonomous Price Intelligence System"
echo "=============================================================================="
echo ""

# 1. Check Python
echo "[1/4] Checking Python environment..."
if command -v python3 &>/dev/null; then
    PYTHON_CMD=python3
elif command -v python &>/dev/null; then
    PYTHON_CMD=python
else
    echo "[ERROR] Python 3 is not installed or not in PATH!"
    echo "Please install Python 3.10+."
    exit 1
fi
echo "   Found: $($PYTHON_CMD --version)"

# 2. Check Node
echo ""
echo "[2/4] Checking Node.js & npm..."
if ! command -v npm &>/dev/null; then
    echo "[ERROR] Node.js / npm is not installed or not in PATH!"
    echo "Please install Node.js from https://nodejs.org/"
    exit 1
fi
echo "   Node: $(node --version)"
echo "   npm: $(npm --version)"

# 3. Setup Backend
echo ""
echo "[3/4] Setting up Backend virtualenv..."
cd "$DIR/backend"
if [ ! -d ".venv" ]; then
    echo "   Creating Python virtual environment in backend/.venv ..."
    $PYTHON_CMD -m venv .venv
fi
source .venv/bin/activate
pip install -q --upgrade pip
pip install -q -r requirements.txt
echo "   Backend packages verified!"
echo "   Downloading the scraper browsers (Camoufox + Chromium, one-time, a few hundred MB)..."
python scripts/install_browsers.py || echo "   Browser download skipped: the scraper still works, it just skips its browser layers. Retry: python scripts/install_browsers.py"

# 4. Setup Frontend
echo ""
echo "[4/4] Setting up Frontend dependencies..."
cd "$DIR/frontend"
if [ ! -d "node_modules" ]; then
    echo "   Installing npm dependencies..."
    npm ci --legacy-peer-deps
else
    echo "   Frontend dependencies present."
fi
echo "   Frontend verified!"

# 5. Make sure an older copy is not still holding the ports (it would keep answering instead of this one)
port_busy() { (ss -ltn 2>/dev/null || netstat -ltn 2>/dev/null) | grep -qE "[:.]$1[[:space:]]"; }
for p in 8000 3000; do
    if port_busy "$p"; then
        echo ""
        echo "[ERROR] Port $p is already in use, most likely by an older PriceHound that is still running."
        echo "Stop it (for example: lsof -i :$p, then kill the PID) and run this script again."
        exit 1
    fi
done

# 6. Launch
echo ""
echo "=============================================================================="
echo "  🚀 Starting Servers..."
echo "  Backend: http://127.0.0.1:8000"
echo "  Frontend: http://localhost:3000"
echo "=============================================================================="

cd "$DIR/backend"
.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload &
BACKEND_PID=$!

cd "$DIR/frontend"
npm run dev &
FRONTEND_PID=$!

trap "kill $BACKEND_PID $FRONTEND_PID; exit" SIGINT SIGTERM EXIT

echo ""
echo "Servers are running! Press Ctrl+C to stop both."
wait
