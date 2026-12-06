.PHONY: demo-backend demo-frontend test lint lock up obs down dashboards export
demo-backend: ## demo workspace, mock AI, no Docker (terminal 1)
	cd backend && NETWORKPILOT_DEMO=1 NETWORKPILOT_AI_PROVIDER=mock NETWORKPILOT_OLLAMA_MODEL=mock:demo NETWORKPILOT_DATA_DIR=../data-demo .venv/bin/python -m uvicorn app.main:app --port 8000 --no-access-log
demo-frontend: ## UI (terminal 2)
	cd frontend && NEXT_TELEMETRY_DISABLED=1 npm run dev -- -H localhost
test: ## all checks CI runs
	cd backend && .venv/bin/python -m pytest -q && .venv/bin/ruff check .
	cd frontend && npm run lint && npm run typecheck && npm run build
lock: ## re-pin Python dependencies
	cd backend && .venv/bin/pip-compile --quiet requirements.in -o requirements.txt && .venv/bin/pip-compile --quiet requirements-dev.in -o requirements-dev.txt
up: ## demo stack in containers
	docker compose up --build
obs: ## demo stack plus Prometheus and Grafana
	docker compose --profile observability up --build
down:
	docker compose --profile observability down -v
dashboards: ## regenerate the Grafana dashboard JSON
	python3 ops/grafana/build_dashboard.py
export: ## build the clean public repo (see scripts/export_public.sh)
	./scripts/export_public.sh
demo-large: ## 50,000 synthetic contacts, to see performance at scale
	cd backend && NETWORKPILOT_DEMO=1 NETWORKPILOT_DEMO_SIZE=50000 NETWORKPILOT_AI_PROVIDER=mock NETWORKPILOT_OLLAMA_MODEL=mock:demo NETWORKPILOT_DATA_DIR=../data-demo-large .venv/bin/python -m uvicorn app.main:app --port 8000 --no-access-log
