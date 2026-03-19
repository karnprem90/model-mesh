# =============================================
# ModelMesh Makefile
# =============================================
#
# WHY A MAKEFILE:
#   Standard interface for common tasks. New developers run `make help`
#   and see everything they can do. No need to remember exact commands.
#
#   `make dev` is easier than "cd docker && docker-compose up -d && cd .. && uvicorn ..."

.PHONY: help install dev stop db-up db-down migrate migrate-create test lint format clean

# Default — show help
help: ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | sort | \
		awk 'BEGIN {FS = ":.*?## "}; {printf "\033[36m%-20s\033[0m %s\n", $$1, $$2}'

# ── Setup ────────────────────────────────────────────────

install: ## Install Python dependencies
	cd backend && pip install -e ".[dev]"

# ── Development ──────────────────────────────────────────

dev: db-up ## Start everything (DB + Redis + backend)
	cd backend && uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

dev-backend: ## Start backend only (assumes DB/Redis already running)
	cd backend && uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

dev-frontend: ## Start frontend dev server
	cd frontend && npm run dev

# ── Database ─────────────────────────────────────────────

db-up: ## Start PostgreSQL and Redis containers
	docker-compose -f docker/docker-compose.yml up -d

db-down: ## Stop and remove containers
	docker-compose -f docker/docker-compose.yml down

db-reset: ## Stop containers, delete volumes, restart
	docker-compose -f docker/docker-compose.yml down -v
	docker-compose -f docker/docker-compose.yml up -d

# ── Migrations ───────────────────────────────────────────

migrate: ## Run all pending migrations
	cd backend && alembic upgrade head

migrate-create: ## Create a new migration (usage: make migrate-create MSG="add users table")
	cd backend && alembic revision --autogenerate -m "$(MSG)"

migrate-downgrade: ## Downgrade one migration
	cd backend && alembic downgrade -1

# ── Testing ──────────────────────────────────────────────

test: ## Run all tests
	cd backend && pytest -v

test-cov: ## Run tests with coverage report
	cd backend && pytest --cov=src --cov-report=term-missing -v

# ── Code Quality ─────────────────────────────────────────

lint: ## Run linter (ruff)
	cd backend && ruff check src/ tests/ app/

format: ## Format code (ruff)
	cd backend && ruff format src/ tests/ app/
	cd backend && ruff check --fix src/ tests/ app/

typecheck: ## Run type checker (mypy)
	cd backend && mypy src/

# ── Cleanup ──────────────────────────────────────────────

clean: ## Remove caches and build artifacts
	find . -type d -name __pycache__ -exec rm -rf {} +
	find . -type d -name .pytest_cache -exec rm -rf {} +
	find . -type d -name .mypy_cache -exec rm -rf {} +
	find . -type d -name .ruff_cache -exec rm -rf {} +
	find . -type f -name "*.pyc" -delete
