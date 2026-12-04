.PHONY: up down logs api-dev web-dev worker lint typecheck test migrate seed-admin seed evaluate check-llm openapi docs-env

up:
	docker compose up -d --build

down:
	docker compose down

logs:
	docker compose logs -f

api-dev:
	cd apps/api && uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

web-dev:
	cd apps/web && npm run dev

worker:
	cd apps/api && python -m app.workers.runner

lint:
	cd apps/api && ruff check .
	cd apps/web && npm run lint

typecheck:
	cd apps/api && mypy app
	cd apps/web && npm run typecheck

test:
	cd apps/api && pytest
	cd apps/web && npm run build

migrate:
	cd apps/api && alembic upgrade head

seed-admin:
	cd apps/api && python -m scripts.seed_admin

seed:
	cd apps/api && python -m scripts.seed

evaluate:
	cd apps/api && python -m scripts.evaluate

check-llm:
	cd apps/api && python -m scripts.check_llm

openapi:
	cd apps/api && python -m scripts.export_openapi

docs-env:
	cd apps/api && python -m scripts.generate_env_docs
