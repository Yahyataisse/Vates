# Stage 1: Build Roman Web UI
FROM node:22-slim AS web-builder
WORKDIR /app/web
COPY web/package*.json ./
RUN npm ci --no-audit --no-fund
COPY web/ ./
RUN npm run build

# Stage 2: Python Runtime
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    VATES_HOME=/data/vates \
    VATES_HOST=0.0.0.0 \
    VATES_PORT=8420

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    cmake \
    curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY pyproject.toml README.md LICENSE ./
COPY vates/ ./vates/
COPY --from=web-builder /app/vates/web_dist ./vates/web_dist

RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir ".[llamacpp]" --extra-index-url https://abetlen.github.io/llama-cpp-python/whl/cpu

RUN mkdir -p /data/vates
VOLUME ["/data/vates"]
EXPOSE 8420

ENTRYPOINT ["vates"]
CMD ["serve", "--host", "0.0.0.0", "--port", "8420"]
