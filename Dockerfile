# syntax=docker/dockerfile:1
# Stage 1: build the web app. Node is used here only and never reaches the final image.
FROM node:22-slim AS web
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci
COPY web/ ./
RUN npm run build

# Stage 2: the Python API image.
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    HF_HOME=/cache/huggingface \
    BESTCART_ENV=hosted \
    BESTCART_DATABASE_URL=sqlite:////data/bestcart.db \
    BESTCART_WEB_DIR=/app/web/dist

WORKDIR /app

# CPU-only torch first, so sentence-transformers does not pull the multi-gigabyte CUDA build.
RUN pip install torch --index-url https://download.pytorch.org/whl/cpu

# Dependencies layer: only the metadata and a package stub, so code edits do not reinstall.
# The install is editable, so the code copied below is what runs and paths stay /app/...
COPY pyproject.toml README.md ./
COPY src/bestcart/__init__.py src/bestcart/__init__.py
RUN pip install -e ".[api,db,agent,ml]"

COPY src ./src
COPY migrations ./migrations
COPY alembic.ini ./
COPY data ./data
COPY --from=web /web/dist ./web/dist

RUN useradd --create-home --uid 10001 app \
    && mkdir -p /cache/huggingface /data \
    && chown -R app:app /cache /data
USER app

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=90s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=3)"

CMD ["sh", "-c", "alembic upgrade head && exec uvicorn bestcart.api.app:create_app --factory --host 0.0.0.0 --port 8000"]
