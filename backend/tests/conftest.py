"""Every test gets a fresh in-memory database. Tests never talk to a real model: they script the answers (see `script`)."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine

import app.models  # noqa: F401  (registers the tables)
from app.assistant import guard, llm
from app.db import get_session
from app.main import app


class Script:
    """Stands in for the model: hands out the prepared replies in order and keeps what it was sent."""

    def __init__(self):
        self.replies: list[llm.LLMReply | Exception] = []
        self.sent: list[list[dict]] = []

    def say(self, text: str = "", *calls: tuple[str, dict | None], stop: str = "stop"):
        self.replies.append(llm.LLMReply(text=text, tool_calls=[llm.ToolCall(f"c{i}", n, a) for i, (n, a) in enumerate(calls)], stop=stop))

    def fail(self, message: str = "down"):
        self.replies.append(llm.LLMError(message))

    def stream(self, messages, tools, model, force=None):
        self.sent.append([dict(m) for m in messages])
        reply = self.replies.pop(0) if self.replies else llm.LLMReply(text="Done.")
        if isinstance(reply, Exception):
            raise reply
        if reply.text:
            yield reply.text
        reply.model = model
        return reply


@pytest.fixture(autouse=True)
def script(monkeypatch):
    s = Script()
    monkeypatch.setattr(llm, "stream", s.stream)
    monkeypatch.setattr(llm, "ready", lambda: True)
    guard.reset()
    return s


@pytest.fixture()
def engine():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    SQLModel.metadata.create_all(engine)
    return engine


@pytest.fixture()
def session(engine):
    with Session(engine) as session:
        yield session


@pytest.fixture()
def client(engine):
    def override():
        with Session(engine) as session:
            yield session

    app.dependency_overrides[get_session] = override
    yield TestClient(app)  # without "with": the start-up (migrations on the real database) does not run
    app.dependency_overrides.clear()
