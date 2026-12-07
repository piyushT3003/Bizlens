.PHONY: dev up down migrate seed test test-backend test-frontend evals typecheck load-test audit

dev:
	@echo "Starting development servers..."
	@powershell -Command "Start-Process powershell -ArgumentList '-NoExit', '-Command', 'cd backend; uvicorn app.main:app --reload --port 8000'; cd frontend; npm run dev"

up:
	docker compose up -d

down:
	docker compose down

migrate:
	cd backend && python -m alembic upgrade head

seed:
	cd backend && python -m app.data.demo_seed

test: test-backend test-frontend

test-backend:
	cd backend && python -m pytest -v

test-frontend:
	cd frontend && npm run test

evals:
	cd backend && python -m evals.runner

typecheck:
	cd frontend && npm run typecheck

load-test:
	cd backend && python -m pytest tests/test_load.py -v

audit:
	cd backend && pip-audit
	cd frontend && npm audit
