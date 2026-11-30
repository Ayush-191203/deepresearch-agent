.PHONY: install dev api web test lint eval eval-rescore build demo shots up

install:            ## install backend + frontend deps
	cd backend && uv sync
	cd frontend && npm ci

api:                ## run the API on :8000
	cd backend && uv run uvicorn app.main:app --reload --port 8000

web:                ## run the UI on :5173 (talks to :8000)
	cd frontend && npm run dev

test:               ## offline tests (no keys needed)
	cd backend && uv run pytest -q
	cd frontend && npm run check

lint:
	cd backend && uv run ruff check .

eval:               ## full eval (needs GEMINI_API_KEY): runs the agent on eval/dataset.json
	cd backend && uv run python -m eval.run_eval

eval-rescore:       ## re-judge saved runs without re-running the agent
	cd backend && uv run python -m eval.run_eval --rescore

build:
	cd frontend && npm run build

demo:               ## re-record the demo fixture from a real run (API must be running)
	cd backend && uv run python -m scripts.record_demo "What is the EU AI Act's risk-based classification, and when do obligations for general-purpose AI models apply?" ../frontend/static/demo/run.json

shots:              ## screenshots (UI preview must run on :4173)
	cd frontend && node scripts/shots.mjs pages http://localhost:4173

up:                 ## docker compose: API + UI
	docker compose up --build
