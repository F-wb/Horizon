FROM ghcr.io/astral-sh/uv:python3.11-trixie-slim

WORKDIR /app

ENV UV_PYTHON_DOWNLOADS=never \
    UV_NO_PROGRESS=1 \
    UV_HTTP_TIMEOUT=120 \
    UV_CONCURRENT_DOWNLOADS=8

COPY pyproject.toml uv.lock README.md LICENSE ./
COPY src ./src
COPY profiles ./profiles

RUN uv sync --frozen --no-dev --no-cache

ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HOME=/tmp \
    TZ=Asia/Shanghai

USER 10001:10001

ENTRYPOINT ["/app/.venv/bin/python", "/app/daily.py"]
