import os
import tempfile
from collections.abc import Callable, Iterator
from typing import Any

# Must be set before the app is imported, so that tests never touch a real database or a real key.
_directory = tempfile.TemporaryDirectory(prefix="guru-tests-")
os.environ["DATABASE_URL"] = f"sqlite:///{_directory.name}/test.db"
os.environ["GEMINI_API_KEY"] = "test-key"
os.environ["FRONTEND_DIST"] = f"{_directory.name}/no-client"

import pytest
from fastapi.testclient import TestClient
from pydantic import BaseModel

from app.db import SessionLocal
from app.gemini.client import GeminiUnavailable
from app.main import app, seed_misconceptions
from app.models import Base
from app.routers import classes, speech
from app.security import ai_limit, sign_in_limit
from app.tutor import boards, jobs, turns


class FakeGemini:
    """Answers each kind of request with whatever the test queued for it, and fails loudly if nothing was."""

    def __init__(self) -> None:
        self.queued: dict[str, list[Any]] = {}
        self.requests: list[tuple[str, str]] = []

    def queue(self, *outputs: BaseModel | Exception, schema: str | None = None) -> None:
        for output in outputs:
            self.queued.setdefault(schema or type(output).__name__, []).append(output)

    def generate(self, schema: type[BaseModel], system: str, parts: list[Any], **_: Any) -> Any:
        self.requests.append((schema.__name__, " ".join(p for p in parts if isinstance(p, str))))
        waiting = self.queued.get(schema.__name__)
        if not waiting and schema.__name__ in ("RedPen", "Twin", "SecondGap"):
            raise GeminiUnavailable("this test has no whiteboard")
        assert waiting, f"unexpected Gemini call for {schema.__name__}"
        output = waiting.pop(0)
        if isinstance(output, Exception):
            raise output
        return output.model_copy(deep=True)


@pytest.fixture
def gemini(monkeypatch: pytest.MonkeyPatch) -> FakeGemini:
    fake = FakeGemini()
    for module in (jobs, boards, turns, classes, speech):
        monkeypatch.setattr(module, "get_gemini", lambda: fake)
    monkeypatch.setattr(jobs, "submit", lambda job, worksheet_id: job(worksheet_id))
    return fake


@pytest.fixture(scope="session")
def _server() -> Iterator[None]:
    with TestClient(app):
        yield


@pytest.fixture(autouse=True)
def clean(_server: None) -> Iterator[None]:
    yield
    sign_in_limit.reset()
    ai_limit.reset()
    with SessionLocal() as db:
        for table in reversed(Base.metadata.sorted_tables):
            db.execute(table.delete())
        db.commit()
        seed_misconceptions(db)


@pytest.fixture
def join() -> Callable[..., TestClient]:
    """Signs up a person and returns a client that carries their cookie."""

    def make(name: str, role: str = "student", **extra: Any) -> TestClient:
        client = TestClient(app)
        email = f"{name.lower().replace(' ', '.')}@example.com"
        body = {"name": name, "email": email, "password": "long enough", "role": role, **extra}
        response = client.post("/api/auth/signup", json=body)
        assert response.status_code == 201, response.text
        return client

    return make
