FROM python:3.12-slim

# --- Prevent unbuffered stdout / stderr (helps Docker logs) ---
ENV PYTHONUNBUFFERED=1
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONPATH="/app"

# --- Create a non‑root user for security ---
RUN groupadd -r appuser && useradd -r -g appuser -m -s /bin/bash appuser

# --- Set the working directory ---
WORKDIR /app

# --- Install system dependencies (minimal) ---
RUN apt-get update && apt-get install -y --no-install-recommends \
    git \
    && rm -rf /var/lib/apt/lists/*

# --- Copy only requirements first (leverages Docker cache) ---
COPY requirements.txt .
COPY requirements-dev.txt .

# --- Install Python dependencies ---
RUN pip install --no-cache-dir -r requirements.txt

# --- Copy the project source code ---
COPY assistant/ ./assistant/
COPY bot.py .
COPY .env.example .env.example  # copy example for Railway env‑var reference

# --- Switch to non‑root user ---
USER appuser

# --- Expose port for Railway (optional; Railway uses its own routing) ---
# The bot does not start a web server by default; it polls Telegram.
# If you run `bot.py --try` or `bot.py --check-claude` locally, it works
# without exposing any port.

# --- Default command: verify Claude CLI is working ---
# Override this at Railway startup with `bot.py --settings-from-env` or
# your own entrypoint.
CMD ["python", "-m", "bot.py", "--check-claude"]