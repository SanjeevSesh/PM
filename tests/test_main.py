from fastapi.testclient import TestClient

from app.main import create_app


def test_root_returns_hello_html(tmp_path) -> None:
    with TestClient(create_app(db_path=tmp_path / "test.sqlite3")) as client:
        response = client.get("/")
    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]
    # When static frontend is not available, returns fallback HTML
    assert "FastAPI" in response.text or "Kanban Studio" in response.text


def test_health_returns_ok(tmp_path) -> None:
    with TestClient(create_app(db_path=tmp_path / "test.sqlite3")) as client:
        response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_root_serves_static_site_when_available(tmp_path) -> None:
    static_dir = tmp_path / "static"
    static_dir.mkdir()
    (static_dir / "index.html").write_text(
        "<!doctype html><html><body><h1>Kanban Studio</h1></body></html>",
        encoding="utf-8",
    )
    with TestClient(
        create_app(static_dir=static_dir, db_path=tmp_path / "test.sqlite3")
    ) as client:
        response = client.get("/")

    assert response.status_code == 200
    assert "Kanban Studio" in response.text
