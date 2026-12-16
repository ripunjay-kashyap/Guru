"""An older database has to come through an upgrade with everything in it."""

import os
import sqlite3
import subprocess
import sys
from pathlib import Path

from app.config import BACKEND_DIR


def alembic(database: Path, *arguments: str) -> None:
    env = {**os.environ, "DATABASE_URL": f"sqlite:///{database}"}
    done = subprocess.run(
        [sys.executable, "-m", "alembic", *arguments], cwd=BACKEND_DIR, env=env, capture_output=True, text=True
    )
    assert done.returncode == 0, done.stdout + done.stderr


def test_an_old_database_is_upgraded_without_losing_anything(tmp_path: Path) -> None:
    database = tmp_path / "old.db"
    alembic(database, "upgrade", "0001")
    with sqlite3.connect(database) as db:
        db.execute(
            "INSERT INTO users (id, name, email, password_hash, role, language, created_at)"
            " VALUES ('u1', 'Asha', 'asha@example.com', 'x', 'student', 'en', '2026-12-01')"
        )
        db.execute(
            "INSERT INTO worksheets (id, student_id, status, problem_text, steps, hints_used, attempts,"
            " created_at, updated_at) VALUES ('w1', 'u1', 'solved', 'Solve x = 1', '[]', 0, 0, '2026-12-01', '2026-12-01')"
        )
        db.execute(
            "INSERT INTO turns (id, worksheet_id, position, kind, text, meta, created_at)"
            " VALUES ('t1', 'w1', 1, 'question', '{}', '{}', '2026-12-01')"
        )
    alembic(database, "upgrade", "head")
    with sqlite3.connect(database) as db:
        assert db.execute("SELECT id, guest_key FROM users").fetchall() == [("u1", None)]
        assert db.execute("SELECT id, example, assignment_id FROM worksheets").fetchall() == [("w1", None, None)]
        assert db.execute("SELECT id FROM turns").fetchall() == [("t1",)]
    alembic(database, "check")
