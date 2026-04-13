import json
from pathlib import Path

from fastapi.testclient import TestClient

from app.ai import (
    get_openai_api_key,
    parse_structured_chat_output,
    run_ping_prompt,
)
from app.main import create_app

AUTH_HEADERS = {"x-username": "user", "x-password": "password"}


class _FakeChoice:
    def __init__(self, content: str):
        self.message = type("Message", (), {"content": content})()


class _FakeChatCompletion:
    def __init__(self, content: str):
        self.choices = [_FakeChoice(content)]


class _FakeChatCompletions:
    def __init__(self, content: str):
        self._content = content

    def create(self, **_kwargs):
        return _FakeChatCompletion(self._content)


class _FakeClient:
    def __init__(self, content: str):
        self.chat = type("Chat", (), {"completions": _FakeChatCompletions(content)})()


def test_get_openai_api_key_raises_when_missing(monkeypatch) -> None:
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    try:
        get_openai_api_key()
    except RuntimeError as error:
        assert "OPENAI_API_KEY is not configured" in str(error)
    else:
        raise AssertionError("Expected RuntimeError when OPENAI_API_KEY is missing")


def test_run_ping_prompt_uses_output_text() -> None:
    client = _FakeClient("4")
    result = run_ping_prompt(client, "gpt-4.1-mini", "2+2")
    assert result == "4"


def test_parse_structured_chat_output_validates_payload() -> None:
    parsed = parse_structured_chat_output(
        json.dumps({"assistant_message": "Done", "updated_board": None})
    )
    assert parsed.assistant_message == "Done"
    assert parsed.updated_board is None


def test_parse_structured_chat_output_rejects_invalid_json() -> None:
    try:
        parse_structured_chat_output("not-json")
    except RuntimeError as error:
        assert "not valid JSON" in str(error)
    else:
        raise AssertionError("Expected RuntimeError for invalid structured JSON")


def test_ai_ping_requires_auth(tmp_path: Path) -> None:
    with TestClient(create_app(db_path=tmp_path / "test.sqlite3")) as client:
        response = client.get("/api/ai/ping")
    assert response.status_code == 401


def test_ai_ping_returns_answer_with_mocked_openai(monkeypatch, tmp_path: Path) -> None:
    from app import main as main_module

    monkeypatch.setattr(main_module, "get_openai_api_key", lambda: "test-key")
    monkeypatch.setattr(main_module, "get_openai_model", lambda: "gpt-4.1-mini")
    monkeypatch.setattr(
        main_module,
        "create_openai_client",
        lambda _api_key: _FakeClient("4"),
    )

    with TestClient(create_app(db_path=tmp_path / "test.sqlite3")) as client:
        response = client.get("/api/ai/ping", headers=AUTH_HEADERS)

    assert response.status_code == 200
    assert response.json() == {"model": "gpt-4.1-mini", "answer": "4"}


def test_ai_ping_returns_500_when_key_missing(monkeypatch, tmp_path: Path) -> None:
    from app import main as main_module

    def raise_missing_key():
        raise RuntimeError("OPENAI_API_KEY is not configured")

    monkeypatch.setattr(main_module, "get_openai_api_key", raise_missing_key)

    with TestClient(create_app(db_path=tmp_path / "test.sqlite3")) as client:
        response = client.get("/api/ai/ping", headers=AUTH_HEADERS)

    assert response.status_code == 500
    assert response.json()["detail"] == "OPENAI_API_KEY is not configured"


def test_ai_ping_returns_502_when_openai_call_fails(monkeypatch, tmp_path: Path) -> None:
    from app import main as main_module

    monkeypatch.setattr(main_module, "get_openai_api_key", lambda: "test-key")
    monkeypatch.setattr(main_module, "get_openai_model", lambda: "gpt-4.1-mini")

    def raise_openai_error(_api_key: str):
        raise RuntimeError("upstream unavailable")

    monkeypatch.setattr(main_module, "create_openai_client", raise_openai_error)

    with TestClient(create_app(db_path=tmp_path / "test.sqlite3")) as client:
        response = client.get("/api/ai/ping", headers=AUTH_HEADERS)

    assert response.status_code == 502
    assert "OpenAI request failed" in response.json()["detail"]


def test_ai_chat_requires_auth(tmp_path: Path) -> None:
    with TestClient(create_app(db_path=tmp_path / "test.sqlite3")) as client:
        response = client.post("/api/ai/chat", json={"message": "hello"})
    assert response.status_code == 401


def test_ai_chat_returns_text_without_board_update(monkeypatch, tmp_path: Path) -> None:
    from app import main as main_module

    monkeypatch.setattr(main_module, "get_openai_api_key", lambda: "test-key")
    monkeypatch.setattr(main_module, "get_openai_model", lambda: "gpt-4.1-mini")
    monkeypatch.setattr(main_module, "create_openai_client", lambda _api_key: object())
    monkeypatch.setattr(
        main_module,
        "run_structured_chat_prompt",
        lambda **_kwargs: json.dumps(
            {"assistant_message": "No board change needed", "updated_board": None}
        ),
    )

    with TestClient(create_app(db_path=tmp_path / "test.sqlite3")) as client:
        response = client.post(
            "/api/ai/chat",
            headers=AUTH_HEADERS,
            json={"message": "what should I do next?", "history": []},
        )

    assert response.status_code == 200
    assert response.json() == {
        "assistant_message": "No board change needed",
        "updated_board": None,
    }


def test_ai_chat_persists_board_update(monkeypatch, tmp_path: Path) -> None:
    from app import main as main_module

    monkeypatch.setattr(main_module, "get_openai_api_key", lambda: "test-key")
    monkeypatch.setattr(main_module, "get_openai_model", lambda: "gpt-4.1-mini")
    monkeypatch.setattr(main_module, "create_openai_client", lambda _api_key: object())

    def fake_structured_prompt(*, board, **_kwargs):
        payload = board.model_dump()
        payload["columns"][0]["title"] = "AI Updated Column"
        return json.dumps(
            {
                "assistant_message": "Updated the board.",
                "updated_board": payload,
            }
        )

    monkeypatch.setattr(main_module, "run_structured_chat_prompt", fake_structured_prompt)

    with TestClient(create_app(db_path=tmp_path / "test.sqlite3")) as client:
        response = client.post(
            "/api/ai/chat",
            headers=AUTH_HEADERS,
            json={"message": "rename backlog", "history": []},
        )
        assert response.status_code == 200
        assert response.json()["updated_board"]["columns"][0]["title"] == "AI Updated Column"

        board_response = client.get("/api/board", headers=AUTH_HEADERS)
        assert board_response.status_code == 200
        assert board_response.json()["columns"][0]["title"] == "AI Updated Column"


def test_ai_chat_returns_502_on_parse_error(monkeypatch, tmp_path: Path) -> None:
    from app import main as main_module

    monkeypatch.setattr(main_module, "get_openai_api_key", lambda: "test-key")
    monkeypatch.setattr(main_module, "get_openai_model", lambda: "gpt-4.1-mini")
    monkeypatch.setattr(main_module, "create_openai_client", lambda _api_key: object())
    monkeypatch.setattr(main_module, "run_structured_chat_prompt", lambda **_kwargs: "not-json")

    with TestClient(create_app(db_path=tmp_path / "test.sqlite3")) as client:
        response = client.post(
            "/api/ai/chat",
            headers=AUTH_HEADERS,
            json={"message": "hello", "history": []},
        )

    assert response.status_code == 502
    assert "OpenAI response parse failed" in response.json()["detail"]
