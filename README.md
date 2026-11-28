# NEXORA – Data Analyst Agent

## P2 (Dashboard & Proxy)

* **Frontend (`frontend/`):** Static HTML/JS/CSS (`chat.html`, `login.html`, `knowledge.html`, `monitoring.html`). Serve with VS Code Live Server on port `5500` (`http://localhost:5500/frontend/chat.html`).
* **Proxy (`proxy/`):** Thin FastAPI proxy. See [proxy/README.md](proxy/README.md) for environment variables, loading `proxy/.env`, running `uvicorn main:app --port 8000` (single process, no `--reload`), generating dev tokens, and running `python -m pytest`.
* **Acceptance:** See [docs/ACCEPTANCE.md](docs/ACCEPTANCE.md) for the full verification matrix and items blocked on P1/P3/P4.
