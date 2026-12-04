# mlean-interview

Esqueleto de API con **Django 5.2 LTS + Django REST Framework**, **PostgreSQL 15** y **Celery + Redis**, dockerizado y con integración continua en GitHub Actions.

## Stack

| Pieza | Elección |
| --- | --- |
| Lenguaje | Python 3.13 |
| Framework | Django 5.2 LTS, Django REST Framework |
| Base de datos | PostgreSQL 15 (`psycopg` 3) |
| Tareas asíncronas | Celery, con Redis 7 como broker y result backend |
| Documentación API | drf-spectacular (OpenAPI 3 + Swagger UI) |
| Dependencias | [uv](https://docs.astral.sh/uv/) (`pyproject.toml` + `uv.lock`) |
| Lint / formato | Ruff (lint + formato) y mypy con `django-stubs` |
| Tests | pytest, pytest-django, factory-boy, pytest-cov (mínimo 80 % de cobertura) |

## Puesta en marcha

Requisitos: Docker y Docker Compose.

```bash
make up          # crea .env desde .env.example (si no existe), construye y arranca todo
make migrate     # aplica migraciones
make superuser   # (opcional) crea un usuario para el admin
```

- API: http://localhost:8000/api/
- Swagger UI: http://localhost:8000/api/docs/
- Esquema OpenAPI: http://localhost:8000/api/schema/
- Admin: http://localhost:8000/admin/

Si los puertos 8000 o 5432 ya están ocupados, cambia `WEB_PORT` / `DB_PORT` en `.env`.

### Dev container (VS Code / Cursor)

Alternativa a `make up` para desarrollar dentro del contenedor, con el intérprete, Ruff, mypy y pytest ya configurados en el editor.

1. Instala la extensión **Dev Containers** (`ms-vscode-remote.remote-containers`).
2. Abre la carpeta del proyecto y ejecuta **Dev Containers: Reopen in Container**.

Al arrancar:

- Se crea `.env` desde `.env.example` si no existe.
- Se levantan `web`, `worker`, `db` y `redis` con el mismo `docker-compose.yml`, más el override `.devcontainer/docker-compose.devcontainer.yml`.
- Se aplican las migraciones.

El contenedor `web` no arranca el servidor por su cuenta: lánzalo desde **Run and Debug → "Django: runserver"** (con breakpoints) o con `python manage.py runserver 0.0.0.0:8000`. El editor reenvía el puerto 8000 automáticamente; si está ocupado en tu máquina, usa otro libre.

Dentro del contenedor los comandos van directos, sin `make` ni `docker compose`: `pytest`, `ruff check .`, `mypy .`, etc.

> El dev container usa su propio proyecto de compose (contenedores y volumen de BD distintos a los de `make up`). No levantes los dos a la vez si ambos publican el puerto 5432: cambia `DB_PORT` en `.env` si lo necesitas.

## Comandos (`make help`)

| Comando | Descripción |
| --- | --- |
| `make up` / `make down` | Arranca / para los servicios |
| `make logs` | Sigue los logs |
| `make migrate` / `make makemigrations` | Migraciones |
| `make shell` | Shell de Django |
| `make test` | Tests con cobertura |
| `make lint` | Ruff (lint + comprobación de formato) y mypy |
| `make format` | Formatea y aplica autofixes de Ruff |
| `make lock` | Regenera `uv.lock` tras editar `pyproject.toml` |

Todos se ejecutan dentro de los contenedores; no hace falta Python ni uv en local.

## Endpoints de ejemplo

| Método | Ruta | Auth | Descripción |
| --- | --- | --- | --- |
| GET | `/api/health/` | Pública | Comprueba PostgreSQL y Redis. Devuelve `200` o `503`. |
| POST | `/api/tasks/ping/` | Sí | Encola la tarea Celery `ping` y devuelve su `task_id` (`202`). |
| GET | `/api/tasks/<task_id>/` | Sí | Estado y resultado de una tarea. |

Autenticación por **token** (`Authorization: Token <key>`) o **sesión**. Por defecto todos los endpoints requieren usuario autenticado.

```bash
# Obtener un token para un usuario existente
docker compose run --rm web python manage.py drf_create_token <username>

curl -X POST -H "Authorization: Token <key>" http://localhost:8000/api/tasks/ping/
curl -H "Authorization: Token <key>" http://localhost:8000/api/tasks/<task_id>/
```

## Estructura

```
config/
  settings/
    base.py      # configuración común, leída de variables de entorno
    dev.py       # desarrollo (DEBUG)
    test.py      # tests (Celery en modo eager, defaults sin .env)
    prod.py      # producción (seguridad, WhiteNoise)
  celery.py      # app de Celery
  urls.py
apps/
  core/          # health check y tareas de ejemplo
    tests/
  users/         # modelo User propio (AUTH_USER_MODEL = users.User)
    tests/       # incluye factories.py (UserFactory)
conftest.py      # fixtures de pytest compartidas (api_client, user, auth_client)
Dockerfile       # multi-stage: target `dev` y `prod`
docker-compose.yml
```

## Configuración

Toda la configuración llega por variables de entorno (ver `.env.example`), leídas con `django-environ`:

| Variable | Descripción |
| --- | --- |
| `DJANGO_SETTINGS_MODULE` | `config.settings.dev` (por defecto en `manage.py`), `test` o `prod` |
| `DJANGO_SECRET_KEY` | Obligatoria |
| `DJANGO_DEBUG` | `True` / `False` |
| `DJANGO_ALLOWED_HOSTS` | Lista separada por comas (obligatoria en prod) |
| `DATABASE_URL` | p. ej. `postgres://app:app@db:5432/app` |
| `REDIS_URL` | p. ej. `redis://redis:6379/0` (broker y result backend por defecto) |

## Docker

- **`dev`**: todas las dependencias (incluidas las de desarrollo); el código se monta como volumen y `runserver` recarga en caliente.
- **`prod`**: solo dependencias de runtime y sin tests, `collectstatic` en build, usuario no root y `gunicorn`. Los estáticos los sirve WhiteNoise.

```bash
docker build --target prod -t mlean-interview:prod .
```

`docker-compose.yml` levanta `web`, `worker` (Celery), `db` (PostgreSQL 15) y `redis`, con healthchecks para que `web` y `worker` esperen a que la base de datos y Redis estén listos.

## Integración continua

`.github/workflows/ci.yml` se ejecuta en cada push a `main` y en cada pull request contra `main`:

1. **lint**: `ruff check`, `ruff format --check` y `mypy`.
2. **test**: comprueba que no falten migraciones y ejecuta `pytest` contra PostgreSQL 15 y Redis reales (service containers), con un mínimo del 80 % de cobertura.
3. **docker-build**: construye la imagen `prod` (sin publicarla) para asegurar que compila.
