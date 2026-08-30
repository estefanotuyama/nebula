.PHONY: bdev fdev backend-up backend-migrate backend-test frontend-test frontend-typecheck lint ruff typecheck gen-events check-gen-events check-agent-instructions verify seed reset-db gen-fixtures

bdev:
	cd backend && uv run uvicorn app.main:app --reload --port 8031

fdev:
	cd frontend && npm run dev

backend-up:
	docker compose up -d --wait

backend-migrate:
	cd backend && uv run alembic upgrade head

backend-test:
	cd backend && uv run pytest tests/ -q

frontend-test:
	cd frontend && npm run test

frontend-typecheck:
	cd frontend && npm run typecheck

lint:
	cd frontend && npm run lint

ruff:
	cd backend && uv run ruff check . && uv run ruff format --check .

typecheck:
	cd backend && uv run pyright

gen-events:
	cd backend && uv run python scripts/generate_stream_events.py

check-gen-events: gen-events
	git diff --exit-code -- backend/app/runs/study_stream_event.schema.json frontend/src/lib/stream/events.generated.ts

check-agent-instructions:
	@printf '@AGENTS.md\n' | cmp -s - CLAUDE.md

verify: check-agent-instructions check-gen-events ruff typecheck backend-test frontend-typecheck lint frontend-test

seed:
	cd backend && uv run python scripts/seed_dev_data.py

seed-review:
	cd backend && FAKE_MODEL=1 uv run python scripts/seed_review_fixture.py

reset-db:
	cd backend && uv run python scripts/reset_db.py && uv run alembic upgrade head

gen-fixtures:
	cd backend && uv run python -m tests.seam.generate_fixtures
