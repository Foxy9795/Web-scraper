FROM python:3.12-slim

WORKDIR /app

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PRICEHOUND_DATA_DIR=/app/data

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    curl \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt \
    && python -m playwright install-deps chromium firefox

COPY . .

# Run as an unprivileged user; /app/data is the only writable location (mount a volume there).
RUN useradd --system --create-home --uid 10001 pricehound \
    && mkdir -p /app/data \
    && chown -R pricehound:pricehound /app/data
USER pricehound

# Browsers for the scraper's browser layers (Camoufox Firefox + Playwright Chromium), installed for the runtime user.
# Failure here is not fatal: the cascade skips a browser layer whose browser is missing.
RUN python scripts/install_browsers.py || true

EXPOSE 8010

HEALTHCHECK --interval=30s --timeout=5s --start-period=40s --retries=3 \
    CMD curl -fsS http://127.0.0.1:8010/health || exit 1

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8010"]
