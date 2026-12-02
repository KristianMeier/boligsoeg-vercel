import pytest
from fastapi.testclient import TestClient

from app import db, enrich
from app.config import get_settings


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path}/t.db")
    monkeypatch.setenv("APP_PASSWORD", "hemmeligt")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")
    monkeypatch.setenv("ENABLE_BACKGROUND", "false")  # ingen rigtige baggrundsjobs/netværk i tests
    get_settings.cache_clear()
    db.reset_engine()
    from app.main import app

    with TestClient(app) as c:
        yield c
    get_settings.cache_clear()
    db.reset_engine()


@pytest.fixture
def authed(client):
    assert client.post("/api/login", json={"password": "hemmeligt"}).status_code == 200
    return client


@pytest.fixture
def fake_ai(monkeypatch):
    monkeypatch.setattr(
        enrich,
        "enrich_home",
        lambda *a, **k: enrich.HomeAI(
            summary="Fin bolig", highlights=["a"], concerns=["b"], questions_for_viewing=["c"]
        ),
    )
    monkeypatch.setattr(
        enrich,
        "compare_homes",
        lambda homes: enrich.ComparisonAI(
            headline="Konklusion", observations=[enrich.Observation(home_id=homes[0].id, title="t", body="b")]
        ),
    )
