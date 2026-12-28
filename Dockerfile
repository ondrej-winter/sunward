FROM node:26-bookworm-slim AS browser
WORKDIR /web
COPY web/package*.json ./
RUN npm ci --no-audit --no-fund
COPY web/index.html web/tsconfig.json ./
COPY web/src/ src/
COPY web/public/ public/
RUN npm run build

FROM python:3.13-slim-bookworm AS backend
COPY --from=ghcr.io/astral-sh/uv:0.13.15 /uv /usr/local/bin/uv
WORKDIR /app
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --locked --no-dev --no-install-project
COPY src/ src/
RUN uv sync --locked --no-dev --no-editable

FROM python:3.13-slim-bookworm
WORKDIR /app
ENV PATH="/app/.venv/bin:$PATH" PYTHONUNBUFFERED=1 HOME=/data
RUN mkdir /data && chown 10001:10001 /data
COPY --from=backend /app/.venv /app/.venv
COPY --from=browser /web/dist web/dist
USER 10001:10001
EXPOSE 8765
CMD ["python", "-m", "sunward.bootstrap.hosted"]
