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
	docker compose run --rm api alembic upgrade head

seed-admin:
	docker compose run --rm api python scripts/seed_admin.py

seed:
	docker compose run --rm api python scripts/seed.py

evaluate:
	docker compose run --rm api python scripts/evaluate.py

check-llm:
	docker compose run --rm api python scripts/check_llm.py

openapi:
	cd apps/api && python -m scripts.export_openapi

docs-env:
	cd apps/api && python -m scripts.generate_env_docs
