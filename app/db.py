import json
import sqlite3
from pathlib import Path

from .board_defaults import DEFAULT_BOARD
from .models import Board

DEFAULT_DB_PATH = Path(__file__).resolve().parents[1] / "data" / "pm.sqlite3"

CREATE_USERS_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS users (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  username TEXT NOT NULL UNIQUE,
  created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
  updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
"""

CREATE_BOARDS_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS boards (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL UNIQUE,
  board_json TEXT NOT NULL,
  created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
  updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
  FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);
"""

CREATE_USERS_USERNAME_INDEX_SQL = """
CREATE INDEX IF NOT EXISTS idx_users_username ON users(username);
"""


def get_connection(db_path: Path) -> sqlite3.Connection:
    connection = sqlite3.connect(db_path)
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def init_database(db_path: Path) -> None:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with get_connection(db_path) as connection:
        connection.execute(CREATE_USERS_TABLE_SQL)
        connection.execute(CREATE_BOARDS_TABLE_SQL)
        connection.execute(CREATE_USERS_USERNAME_INDEX_SQL)


def _ensure_user(connection: sqlite3.Connection, username: str) -> int:
    connection.execute(
        """
        INSERT INTO users (username)
        VALUES (?)
        ON CONFLICT(username) DO NOTHING
        """,
        (username,),
    )
    row = connection.execute(
        "SELECT id FROM users WHERE username = ?",
        (username,),
    ).fetchone()
    if not row:
        raise RuntimeError("Failed to resolve user id")
    return int(row[0])


def _ensure_board(connection: sqlite3.Connection, user_id: int) -> None:
    connection.execute(
        """
        INSERT INTO boards (user_id, board_json)
        VALUES (?, ?)
        ON CONFLICT(user_id) DO NOTHING
        """,
        (user_id, json.dumps(DEFAULT_BOARD)),
    )


def get_or_create_board(db_path: Path, username: str) -> Board:
    with get_connection(db_path) as connection:
        user_id = _ensure_user(connection, username)
        _ensure_board(connection, user_id)
        row = connection.execute(
            "SELECT board_json FROM boards WHERE user_id = ?",
            (user_id,),
        ).fetchone()
        if not row:
            raise RuntimeError("Failed to load board row")
    board_json = json.loads(str(row[0]))
    return Board.model_validate(board_json)


def upsert_board(db_path: Path, username: str, board: Board) -> Board:
    with get_connection(db_path) as connection:
        user_id = _ensure_user(connection, username)
        serialized_board = board.model_dump_json()
        connection.execute(
            """
            INSERT INTO boards (user_id, board_json)
            VALUES (?, ?)
            ON CONFLICT(user_id)
            DO UPDATE SET
              board_json = excluded.board_json,
              updated_at = (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
            """,
            (user_id, serialized_board),
        )
    return board
