# --- 1) Byg Angular ---
FROM node:22-slim AS web
WORKDIR /web
COPY frontend/package*.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build -- --configuration production

# --- 2) Backend + statiske filer ---
FROM mcr.microsoft.com/playwright/python:v1.49.0-noble
ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 STATIC_DIR=/app/static DATABASE_URL=sqlite:////data/app.db
WORKDIR /app/backend
COPY backend/pyproject.toml ./
RUN mkdir app && touch app/__init__.py && pip install --no-cache-dir . && rm -rf app
COPY backend/ ./
# Stationsdata opdateres ved build; fejler Overpass, beholdes den medfølgende fil.
RUN python scripts/update_stations.py || true
COPY --from=web /web/dist/boligjagt/browser /app/static
RUN mkdir -p /data
VOLUME /data
EXPOSE 8000
HEALTHCHECK CMD python -c "import urllib.request as u;u.urlopen('http://localhost:8000/api/health')" || exit 1
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --forwarded-allow-ips='*'"]
