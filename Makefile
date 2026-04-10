.PHONY: dev lint build install

# Start Vite dev server with HMR (http://localhost:5173)
dev:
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
