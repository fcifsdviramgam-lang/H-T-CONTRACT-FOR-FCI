# Stage 1: Build React + TypeScript + Tailwind PWA
FROM node:22-alpine AS frontend-builder
WORKDIR /app/frontend
COPY frontend/package.json frontend/package-lock.json* ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

# Stage 2: Python FastAPI + PostgreSQL Runtime
FROM python:3.11-slim
WORKDIR /app/backend
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

RUN apt-get update && apt-get install -y --no-install-recommends libpq-dev gcc tesseract-ocr tesseract-ocr-eng && rm -rf /var/lib/apt/lists/*

COPY backend/requirements.txt ./
RUN pip install --no-cache-dir --upgrade 'setuptools>=84.1.0' && pip install --no-cache-dir -r requirements.txt

COPY backend/ ./
COPY --from=frontend-builder /app/frontend/dist /app/frontend/dist

EXPOSE 8000
CMD ["sh", "-c", "attempt=1; until alembic upgrade head; do if [ \"$attempt\" -ge 5 ]; then exit 1; fi; attempt=$((attempt + 1)); sleep 2; done; exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
