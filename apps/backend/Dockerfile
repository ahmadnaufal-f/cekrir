# The API uses glibc Linux wheels; PostgreSQL and Redis use their own images.
FROM ghcr.io/astral-sh/uv:0.13.6 AS uv
FROM python:3.12-slim-bookworm AS base

RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates ffmpeg \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --system cekrir \
    && useradd --system --no-create-home --gid cekrir cekrir

WORKDIR /workspace/apps/backend
ENV UV_LINK_MODE=copy \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/workspace/apps/backend/.venv/bin:$PATH"

FROM base AS builder
COPY --from=uv /uv /uvx /bin/
COPY pyproject.toml uv.lock ./
# Require prebuilt dependency wheels so small VMs do not compile native packages.
RUN --mount=type=cache,id=cekrir-uv-glibc-cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --no-install-project --no-build
COPY src ./src
COPY migrations ./migrations
COPY alembic.ini ./alembic.ini
RUN --mount=type=cache,id=cekrir-uv-glibc-cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --no-build

FROM base AS runtime
COPY --from=builder /workspace/apps/backend /workspace/apps/backend
RUN mkdir -p /var/lib/cekrir/cctv-photos \
    && chown -R cekrir:cekrir /var/lib/cekrir \
    && ffmpeg -version \
    && python -c "import alembic, bcrypt, cekrir.main, psycopg, redis, zxingcpp"
USER cekrir
CMD ["uvicorn", "cekrir.main:app", "--host", "0.0.0.0", "--port", "8000"]
