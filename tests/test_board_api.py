import sqlite3
from pathlib import Path

from fastapi.testclient import TestClient

from app.db import init_database
from app.main import create_app

AUTH_HEADERS = {"x-username": "user", "x-password": "password"}


def test_init_database_creates_tables_and_is_idempotent(tmp_path: Path) -> None:
    db_path = tmp_path / "pm.sqlite3"

    init_database(db_path)
    init_database(db_path)

    assert db_path.exists()
    with sqlite3.connect(db_path) as connection:
        table_names = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            ).fetchall()
        }
    assert "users" in table_names
    assert "boards" in table_names


def test_get_board_requires_auth(tmp_path: Path) -> None:
    with TestClient(create_app(db_path=tmp_path / "pm.sqlite3")) as client:
        response = client.get("/api/board")

    assert response.status_code == 401
    assert response.json() == {"detail": "Unauthorized"}


def test_get_board_returns_seeded_board_and_creates_rows(tmp_path: Path) -> None:
    db_path = tmp_path / "pm.sqlite3"
    with TestClient(create_app(db_path=db_path)) as client:
        response = client.get("/api/board", headers=AUTH_HEADERS)

    assert response.status_code == 200
    payload = response.json()
    assert "columns" in payload
    assert "cards" in payload
    assert len(payload["columns"]) == 5
    with sqlite3.connect(db_path) as connection:
        user_count = connection.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        board_count = connection.execute("SELECT COUNT(*) FROM boards").fetchone()[0]
    assert user_count == 1
    assert board_count == 1


def test_put_board_rejects_invalid_payload(tmp_path: Path) -> None:
    with TestClient(create_app(db_path=tmp_path / "pm.sqlite3")) as client:
        response = client.put(
            "/api/board",
            headers=AUTH_HEADERS,
            json={"columns": "not-a-list", "cards": {}},
        )

    assert response.status_code == 422


def test_put_board_persists_and_get_returns_updated_state(tmp_path: Path) -> None:
    with TestClient(create_app(db_path=tmp_path / "pm.sqlite3")) as client:
        initial = client.get("/api/board", headers=AUTH_HEADERS)
        assert initial.status_code == 200
        board = initial.json()
        board["columns"][0]["title"] = "Updated Backlog"

        update = client.put("/api/board", headers=AUTH_HEADERS, json=board)
        assert update.status_code == 200
        assert update.json()["columns"][0]["title"] == "Updated Backlog"

        refetched = client.get("/api/board", headers=AUTH_HEADERS)
        assert refetched.status_code == 200
        assert refetched.json()["columns"][0]["title"] == "Updated Backlog"
