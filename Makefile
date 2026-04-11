.PHONY: frontend-dev lint build install ruff frontend-test backend-up backend-dev backend-migrate backend-test backend-install backend-ruff backend-seed

# Start Vite dev server with HMR (http://localhost:5173)
frontend-dev:
	cd frontend && npm run dev

# Run ESLint on all frontend source files
lint:
	cd frontend && npm run lint

# Type-check with tsc and build production bundle
build:
	cd frontend && npm run build

# Install frontend dependencies
install:
	cd frontend && npm install

# Run Vitest unit/component tests
frontend-test:
	cd frontend && npm run test

# Run pytest suite against the test database
backend-test:
	$(MAKE) -C backend backend-test

# Fix and format all Python source files with ruff
ruff:
	$(MAKE) -C backend backend-ruff

# Backend targets — delegate to backend/Makefile
backend-up backend-dev backend-migrate backend-install backend-ruff backend-seed:
	$(MAKE) -C backend $@
