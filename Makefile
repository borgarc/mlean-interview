COMPOSE := docker compose
RUN := $(COMPOSE) run --rm web

.DEFAULT_GOAL := help
.PHONY: help up down logs build migrate makemigrations superuser shell test lint format lock

help: ## Show available commands
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-16s\033[0m %s\n", $$1, $$2}'

.env:
	cp .env.example .env

up: .env ## Build and start all services in the background
	$(COMPOSE) up --build -d

down: ## Stop all services
	$(COMPOSE) down

logs: ## Follow service logs
	$(COMPOSE) logs -f

build: .env ## Build the Docker image
	$(COMPOSE) build

migrate: .env ## Apply database migrations
	$(RUN) python manage.py migrate

makemigrations: .env ## Create new migrations
	$(RUN) python manage.py makemigrations

superuser: .env ## Create a Django superuser
	$(RUN) python manage.py createsuperuser

shell: .env ## Open a Django shell
	$(RUN) python manage.py shell

test: .env ## Run the test suite with coverage
	$(RUN) pytest

lint: .env ## Run ruff (lint + format check) and mypy
	$(RUN) sh -c "ruff check . && ruff format --check . && mypy ."

format: .env ## Auto-format and auto-fix lint issues
	$(RUN) sh -c "ruff format . && ruff check --fix ."

lock: .env ## Refresh uv.lock after editing pyproject.toml
	$(RUN) uv lock
