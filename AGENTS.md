# tz-fabric Instructions

## Responsibility and stack

This repository owns the Fabric Analyzer web application: a React/TypeScript frontend in `frontend/` and a Python FastAPI backend in `backend/`. The backend exposes fabric analysis, upload, chat, and image-search routes; it uses integrations including MongoDB, vector databases, Groq, and MCP. Keep frontend and backend changes in their respective directories and preserve their HTTP contract.

For product and setup context, see the root [`README.md`](README.md), [`backend/README.md`](backend/README.md), and [`frontend/README.md`](frontend/README.md). The architecture principles are in [`docs/architecture.md`](docs/architecture.md). Verify documented setup instructions against current manifests and workflows when they differ.

## Architectural constraints

- Keep `tz-fabric` an independent repository. Do not merge it with `tz-client`, `tz-server`, or `tz-script`, or add shared packages without an explicit architectural decision.
- The frontend is a Vite React application under `frontend/`; its dependencies, scripts, and environment variable samples are in that directory. The Python service and its routes are under `backend/`.
- The FastAPI service registers application routes under `API_PREFIX` in `backend/main.py`. Check the current route registration and frontend API configuration before changing paths or request/response shapes.
- Treat external systems such as MongoDB, Groq, object storage, and vector databases as configured integrations, not as services whose deployment is defined by this repository unless a tracked config confirms it.
- Do not read, copy, expose, or commit real `.env` values, API keys, database credentials, or storage credentials. Use the `.env.sample` files as templates and keep secrets server-side; do not put secrets in `VITE_` variables because these are bundled into browser code.
- Preserve input validation and existing API compatibility when changing upload, image processing, search, or analysis behavior.

## Verified development commands

Frontend commands run from `frontend/`:

- `npm ci` — install locked dependencies
- `npm run dev` — start the Vite development server
- `npm run lint` — run Biome and ESLint
- `npm test` — run Vitest
- `npm run build` — run TypeScript project builds and create the Vite production bundle
- `npm start` — preview the built frontend on port 5173

Backend commands run from `backend/` after installing Poetry dependencies:

- `poetry install --all-extras --with dev` — install backend dependencies, optional extras, and development tools
- `poetry run fabric dev` — start the FastAPI development server (default port 8002)
- `poetry run fabric prod` — start the production-mode server
- `poetry run lint` — run Black, Flake8, mypy, and Ruff
- `poetry build` — build the Python distribution

The frontend has a configured Vitest test script. The tracked workflows run frontend lint/build and backend lint/build; they do not run Vitest. Do not claim tests or checks ran unless they were actually run.

## Deployment

The tracked production workflow deploys on pushes to `release` over SSH. It builds and refreshes the frontend through PM2, installs backend dependencies, and restarts `mcp-backend.service`. The workflow does not define external DNS, edge routing, or the managed database, model, and storage services. Do not commit or push without explicit permission.
