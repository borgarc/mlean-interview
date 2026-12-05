# mlean-interview

Django 5.2 + Django REST Framework + PostgreSQL 15, dockerizado, con CI en GitHub Actions.

## Requisitos

- Docker y Docker Compose
- `make`

## Puesta en marcha

```bash
cp .env.example .env
make up
```

La aplicación queda disponible en http://localhost:8000 (admin en `/admin/`).
Las migraciones se aplican automáticamente al arrancar el servicio `web`.

### Dev Container

El repo incluye un [Dev Container](https://containers.dev/) (`.devcontainer/`) que reutiliza el `docker-compose.yml`.
En VS Code: *Dev Containers: Reopen in Container*. Levanta `web` y `db`, crea el `.env` si no existe
y configura el intérprete (`/opt/venv`), pytest y ruff (formato al guardar).

## Comandos

| Comando | Descripción |
|---|---|
| `make up` | Construye y levanta los servicios (`web`, `db`) |
| `make down` | Para los servicios |
| `make migrate` | Aplica migraciones |
| `make makemigrations` | Genera migraciones |
| `make shell` | Shell de Django |
| `make test` | Ejecuta los tests con pytest |
| `make lint` | Ejecuta `ruff check` y `ruff format --check` |
| `make format` | Corrige y formatea el código con ruff |

## Estructura

```
config/        # settings, urls, wsgi/asgi
<app>/         # apps de Django en la raíz, cada una con su carpeta tests/
```

La configuración se lee de variables de entorno (ver `.env.example`).

## Stack y decisiones

- **Dependencias**: [uv](https://docs.astral.sh/uv/) con `pyproject.toml` y `uv.lock`.
- **Linter/formatter**: [ruff](https://docs.astral.sh/ruff/).
- **Tests**: pytest + pytest-django.
- **CI**: GitHub Actions en cada pull request a `main` con dos jobs: `lint` (ruff) y `test` (pytest contra PostgreSQL 15).
