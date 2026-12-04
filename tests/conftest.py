from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, SQLModel, create_engine
from sqlmodel.pool import StaticPool

from lastbite import api, db
from lastbite.seed import DEMO_PASSWORD, seed

TODAY = date(2026, 6, 15)


@pytest.fixture
def engine():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    from lastbite import models  # noqa: F401

    SQLModel.metadata.create_all(engine)
    with Session(engine) as s:
        seed(s, today=TODAY)
    return engine


@pytest.fixture
def client(engine, monkeypatch):
    monkeypatch.setattr(db, "_engine", engine)

    def session_override():
        with Session(engine) as s:
            yield s

    api.app.dependency_overrides[db.session] = session_override
    api.app.dependency_overrides[api.today] = lambda: TODAY
    # don't start the background scan loop in tests
    monkeypatch.setattr(api, "scan_forever", _noop)
    with TestClient(api.app) as c:
        yield c
    api.app.dependency_overrides.clear()


async def _noop():
    return None


@pytest.fixture
def owner(client):
    res = client.post("/api/login", json={"email": "bole@lastbite.demo", "password": DEMO_PASSWORD})
    return {"Authorization": f"Bearer {res.json()['token']}"}
