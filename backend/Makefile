.PHONY: backend-up bdev backend-migrate backend-test backend-install backend-ruff backend-seed phoenix phoenix-install

# Start PostgreSQL in the background (http://localhost:5432)
backend-up:
	docker compose up -d

# Start FastAPI dev server with hot reload (http://localhost:8031)
bdev:
	uv run uvicorn app.main:app --reload --port 8031

# Apply all pending Alembic migrations to the database
backend-migrate:
	uv run alembic upgrade head

# Run the test suite with verbose output
backend-test:
	uv run pytest tests/ -v

# Install/sync all dependencies from pyproject.toml (including dev extras)
backend-install:
	uv sync --extra dev

# Fix and format all Python source files with ruff
backend-ruff:
	uv run ruff check --fix . && uv run ruff format .

# Populate database with sample folders and studies
backend-seed:
	uv run python -m scripts.seed

# Install Phoenix server (run once)
phoenix-install:
	uv pip install "arize-phoenix>=4.0"

# Start Phoenix tracing UI (http://localhost:6006)
phoenix:
	uv run python -m phoenix.server.main serve
