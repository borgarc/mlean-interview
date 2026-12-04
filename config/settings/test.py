import os

# Sensible defaults so tests (and mypy's Django plugin) work without a .env file.
# Real environment variables (e.g. in docker compose or CI) take precedence.
os.environ.setdefault("DJANGO_SECRET_KEY", "insecure-test-secret-key")
os.environ.setdefault("DATABASE_URL", "postgres://app:app@localhost:5432/app")
os.environ.setdefault("REDIS_URL", "redis://localhost:6379/0")

from .base import *  # noqa: E402, F403

DEBUG = False

PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]

# Run Celery tasks synchronously and keep their results in memory.
CELERY_TASK_ALWAYS_EAGER = True
CELERY_TASK_EAGER_PROPAGATES = True
CELERY_TASK_STORE_EAGER_RESULT = True
CELERY_RESULT_BACKEND = "cache+memory://"
