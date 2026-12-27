FROM node:24-alpine AS web
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci
COPY web .
RUN npm run build

FROM python:3.13-slim

ENV PYTHONUNBUFFERED=1 UV_PROJECT_ENVIRONMENT=/usr/local UV_COMPILE_BYTECODE=1 UV_NO_CACHE=1
ENV DATA_DIR=/data WEB_DIR=/app/web

WORKDIR /app
COPY server/pyproject.toml server/uv.lock ./
COPY server/immich_multi_sync ./immich_multi_sync
RUN --mount=from=ghcr.io/astral-sh/uv:0.8.4,source=/uv,target=/bin/uv uv sync --frozen --no-dev --no-editable
COPY --from=web /web/build/client ./web
RUN install -d -o 1000 -g 1000 /data

USER 1000:1000
VOLUME /data
EXPOSE 8080
HEALTHCHECK --start-period=30s CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080/api/health')"]
CMD ["python", "-m", "immich_multi_sync"]
