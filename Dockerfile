FROM python:3.11-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=3000

# Upgrade pip for security fixes and install pinned Python dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade "pip>=26.2" && \
    pip install --no-cache-dir -r requirements.txt

# Create non-root user and writable data directory for SQLite persistence
RUN useradd --create-home --uid 10001 --shell /bin/sh asha && \
    mkdir -p /app/data && \
    chown -R asha:asha /app

# Copy project files with non-root ownership
COPY --chown=asha:asha . .

USER asha

EXPOSE 3000

HEALTHCHECK --interval=10s --timeout=5s --start-period=20s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:3000/health', timeout=3)" || exit 1

CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "3000"]
