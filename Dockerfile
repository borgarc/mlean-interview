# syntax=docker/dockerfile:1

# ---------------------------------------------------------------------------
# base: Python runtime + uv, shared by every stage
# ---------------------------------------------------------------------------
FROM python:3.13-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    PATH="/opt/venv/bin:$PATH"

COPY --from=ghcr.io/astral-sh/uv:0.9.5 /uv /usr/local/bin/uv

RUN groupadd --system app && useradd --system --gid app --home-dir /app app

WORKDIR /app

# ---------------------------------------------------------------------------
# dev: all dependency groups, code is bind-mounted by docker compose
# ---------------------------------------------------------------------------
FROM base AS dev

# git is needed when working inside the container (VS Code dev container).
RUN apt-get update \
    && apt-get install -y --no-install-recommends git \
    && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-install-project

COPY . .

EXPOSE 8000
CMD ["python", "manage.py", "runserver", "0.0.0.0:8000"]

# ---------------------------------------------------------------------------
# prod: runtime dependencies only, non-root user, gunicorn
# ---------------------------------------------------------------------------
FROM base AS prod

COPY pyproject.toml uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --no-install-project

COPY --chown=app:app . .

# collectstatic only needs importable settings, not real services.
RUN DJANGO_SETTINGS_MODULE=config.settings.prod \
    DJANGO_SECRET_KEY=collectstatic-only \
    DJANGO_ALLOWED_HOSTS=localhost \
    DATABASE_URL=sqlite://:memory: \
    REDIS_URL=redis://localhost:6379/0 \
    python manage.py collectstatic --noinput

USER app

ENV DJANGO_SETTINGS_MODULE=config.settings.prod

EXPOSE 8000
CMD ["gunicorn", "config.wsgi:application", "--bind", "0.0.0.0:8000", "--workers", "3", "--access-logfile", "-"]
