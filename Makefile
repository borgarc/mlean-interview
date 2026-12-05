.PHONY: up down build migrate makemigrations shell test lint format

up:
	docker compose up --build

down:
	docker compose down

build:
	docker compose build

migrate:
	docker compose run --rm web python manage.py migrate

makemigrations:
	docker compose run --rm web python manage.py makemigrations

shell:
	docker compose run --rm web python manage.py shell

test:
	docker compose run --rm web pytest

lint:
	docker compose run --rm web sh -c "ruff check . && ruff format --check ."

format:
	docker compose run --rm web sh -c "ruff check --fix . && ruff format ."
