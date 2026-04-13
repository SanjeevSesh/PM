# Backend Agent Notes

## Current scope (Parts 2-8)

- Framework: FastAPI
- Entry point: `backend/app/main.py`
- Routes:
  - `GET /` serves static exported frontend when present, otherwise fallback hello-world HTML
  - `GET /api/health` returns `{"status":"ok"}`
  - `GET /api/board` returns current user's board JSON (creates seeded board on first access)
  - `PUT /api/board` validates and replaces current user's board JSON
  - `GET /api/ai/ping` runs a live OpenAI sanity prompt (`2+2`) and returns model + answer
  - `POST /api/ai/chat` sends board + history + message to OpenAI and returns structured output (`assistant_message`, optional `updated_board`)
- Tests:
  - `backend/tests/test_main.py` (fallback root HTML + health + static serving checks)
  - `backend/tests/test_board_api.py` (db init/idempotency, auth, validation, persistence)
  - `backend/tests/test_ai.py` (OpenAI config handling, structured output parsing, mocked ping/chat success/failure, board persistence on AI update)

## Local test command

- `uv run --project backend pytest backend/tests -q`

## Container runtime

- Docker image is defined at project root `Dockerfile`
- Service wiring is in root `docker-compose.yml`
- App command runs `uvicorn backend.app.main:app --host 0.0.0.0 --port 8000`

## Static frontend serving

- FastAPI entrypoint uses `create_app()` and mounts `backend/static` when `index.html` exists.
- Docker multi-stage build creates frontend static export from `frontend/` and copies `/frontend/out` to `backend/static`.

## Database

- Engine: SQLite via Python stdlib `sqlite3`.
- Default DB path: `backend/data/pm.sqlite3`.
- Startup initialization is handled via FastAPI lifespan (`init_database`).
- Tables:
  - `users` (`username` unique)
  - `boards` (`user_id` unique, one JSON blob per user)
- Seed/default board is inserted on first board access for a user.

## API auth model (MVP)

- Board and AI endpoints require request headers:
  - `x-username: user`
  - `x-password: password`
- Missing/invalid credentials return `401 {"detail":"Unauthorized"}`.

## OpenAI connectivity

- OpenAI SDK is configured in `backend/app/ai.py`.
- API key source: `OPENAI_API_KEY` environment variable.
- Model source: `OPENAI_MODEL` environment variable; default is `gpt-4.1-mini`.
- `/api/ai/ping` behavior:
  - `500` if API key is missing
  - `502` if upstream OpenAI request fails
- `/api/ai/chat` behavior:
  - input: `{ message: string, history: [{ role, content }, ...] }`
  - sends current board plus input context to OpenAI Structured Outputs
  - validates structured JSON response with Pydantic
  - persists returned `updated_board` when present
