from pathlib import Path
from contextlib import asynccontextmanager

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException

# Load environment variables from .env file
load_dotenv()
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles

from .ai import (
    create_openai_client,
    get_openai_api_key,
    get_openai_model,
    parse_structured_chat_output,
    run_ping_prompt,
    run_structured_chat_prompt,
)
from .auth import require_mvp_user
from .db import DEFAULT_DB_PATH, get_or_create_board, init_database, upsert_board
from .models import AIChatRequest, AIChatResponse, Board

STATIC_DIR = Path(__file__).resolve().parents[1] / "static"


def create_app(static_dir: Path | None = None, db_path: Path | None = None) -> FastAPI:
    resolved_db_path = db_path or DEFAULT_DB_PATH

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        init_database(resolved_db_path)
        yield

    app = FastAPI(title="PM MVP Backend", version="0.1.0", lifespan=lifespan)

    @app.get("/api/health")
    def health_check() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/api/board", response_model=Board)
    def read_board(username: str = Depends(require_mvp_user)) -> Board:
        return get_or_create_board(resolved_db_path, username)

    @app.put("/api/board", response_model=Board)
    def write_board(board: Board, username: str = Depends(require_mvp_user)) -> Board:
        return upsert_board(resolved_db_path, username, board)

    @app.get("/api/ai/ping")
    def ai_ping(username: str = Depends(require_mvp_user)) -> dict[str, str]:
        _ = username
        try:
            api_key = get_openai_api_key()
        except RuntimeError as error:
            raise HTTPException(status_code=500, detail=str(error)) from error

        model = get_openai_model()
        try:
            client = create_openai_client(api_key)
            answer = run_ping_prompt(client, model, "2+2")
        except Exception as error:
            raise HTTPException(status_code=502, detail=f"OpenAI request failed: {error}") from error

        return {"model": model, "answer": answer}

    @app.post("/api/ai/chat", response_model=AIChatResponse)
    def ai_chat(payload: AIChatRequest, username: str = Depends(require_mvp_user)) -> AIChatResponse:
        try:
            api_key = get_openai_api_key()
        except RuntimeError as error:
            raise HTTPException(status_code=500, detail=str(error)) from error

        model = get_openai_model()
        board = get_or_create_board(resolved_db_path, username)

        try:
            client = create_openai_client(api_key)
            raw_output = run_structured_chat_prompt(
                client=client,
                model=model,
                board=board,
                history=payload.history,
                message=payload.message,
            )
            structured = parse_structured_chat_output(raw_output)
        except RuntimeError as error:
            raise HTTPException(status_code=502, detail=f"OpenAI response parse failed: {error}") from error
        except Exception as error:
            raise HTTPException(status_code=502, detail=f"OpenAI request failed: {error}") from error

        updated_board = None
        if structured.updated_board is not None:
            updated_board = upsert_board(resolved_db_path, username, structured.updated_board)

        return AIChatResponse(
            assistant_message=structured.assistant_message,
            updated_board=updated_board,
        )

    resolved_static_dir = static_dir or STATIC_DIR
    if (resolved_static_dir / "index.html").exists():
        app.mount("/", StaticFiles(directory=resolved_static_dir, html=True), name="site")
    else:

        @app.get("/", response_class=HTMLResponse)
        def read_root() -> str:
            return """
            <!doctype html>
            <html lang="en">
              <head>
                <meta charset="utf-8" />
                <meta name="viewport" content="width=device-width, initial-scale=1" />
                <title>PM MVP Backend</title>
              </head>
              <body>
                <h1>Hello from FastAPI</h1>
                <p>Scaffolding is up. API check: <code>/api/health</code></p>
              </body>
            </html>
            """

    return app


app = create_app()
