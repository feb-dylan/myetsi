"""Alembic migrations, the real e5 embedder, and textbook sources in the APIs."""

import uuid

import numpy as np
import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from fastapi.testclient import TestClient
from sqlalchemy import inspect

from app.core.config import Settings
from app.db.database import make_engine
from app.db.migrate import BACKEND_DIR
from app.main import app
from app.models import Base
from app.services.ai_tutor import AITutorService
from app.services.textbook_retrieval import Passage
from tests.test_ai_tutor import FakeModel
from tests.test_rag_tutor import FakeRetrieval


def test_migrations_create_the_model_schema(tmp_path):
    url = f"sqlite:///{(tmp_path / 'm.db').as_posix()}"
    engine = make_engine(url)
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    config.attributes["configure_logger"] = False
    with engine.begin() as connection:
        config.attributes["connection"] = connection
        command.upgrade(config, "head")
    tables = set(inspect(engine).get_table_names())
    assert {
        "grades",
        "subjects",
        "textbooks",
        "textbook_chunks",
        "users",
        "student_profiles",
        "auth_sessions",
        "conversations",
        "messages",
        "learning_sessions",
    } <= tables
    with engine.connect() as connection:
        diff = compare_metadata(MigrationContext.configure(connection), Base.metadata)
    assert diff == [], f"models and migrations differ: {diff}"


def test_relative_sqlite_url_is_resolved_against_backend():
    settings = Settings(_env_file=None, database_url="sqlite:///data/x.db")
    assert settings.database_url_resolved == "sqlite:///" + (BACKEND_DIR / "data/x.db").as_posix()
    other = Settings(_env_file=None, database_url="postgresql+psycopg://u:p@h/db")
    assert other.database_url_resolved == "postgresql+psycopg://u:p@h/db"


settings = Settings(_env_file=None)
needs_e5 = pytest.mark.skipif(
    not (settings.embedding_model_path / "model.safetensors").is_file(),
    reason="e5 weights not downloaded (python -m scripts.download_models)",
)


@pytest.mark.slow
@needs_e5
def test_real_e5_ranks_burmese_passages():
    from app.services.rag.embedder import E5Embedder

    embedder = E5Embedder(settings.embedding_model_path)
    passages = embedder.embed_passages(
        [
            "အလင်းဓာတ်ပေါင်းဖွဲ့ခြင်းသည် အပင်များက နေရောင်ခြည်ဖြင့် အစာ ထုတ်လုပ်ခြင်း ဖြစ်သည်။",
            "အက်ဆစ်များ၏ pH တန်ဖိုးသည် ၇ အောက် ဖြစ်သည်။",
        ]
    )
    assert passages.shape == (2, 384)
    assert np.allclose(np.linalg.norm(passages, axis=1), 1.0, atol=1e-5)
    query = embedder.embed_query("အပင်တွေ အစာ ဘယ်လို ချက်လဲ")
    assert int(np.argmax(passages @ query)) == 0


PASSAGE = Passage(uuid.uuid4(), uuid.uuid4(), "ဇီဝဗေဒ", "အခန်း ၂", 3, "...", 0.9)


@pytest.fixture
def rag_app():
    retrieval = FakeRetrieval(passages=[PASSAGE])
    retrieval.textbook_titles = lambda grade, subject: ["ဇီဝဗေဒ"] if subject == "biology" else []
    app.state.retrieval = retrieval
    app.state.tutor = AITutorService(
        FakeModel(reply="အဖြေ။\nSOURCES: 1"), Settings(_env_file=None), retrieval
    )
    yield TestClient(app)
    app.state.retrieval = None
    app.state.tutor = None


def test_ask_returns_sources(rag_app):
    response = rag_app.post(
        "/api/ai/ask", json={"question": "မေး", "grade": 12, "subject": "biology"}
    )
    body = response.json()
    assert body["grounded"] is True
    assert body["sources"] == [{"textbook": "ဇီဝဗေဒ", "chapter": "အခန်း ၂", "page": 3}]
    assert "စာမျက်နှာ ၃" in body["answer"]


def test_websocket_answer_has_sources(rag_app):
    with rag_app.websocket_connect(
        "/ws/learning-session", headers={"origin": "http://localhost:5173"}
    ) as ws:
        ws.send_json({"type": "start", "grade": 12, "subject": "biology", "speak": False})
        ws.receive_json()
        ws.send_json({"type": "ask_text", "question": "မေး", "turn": 1})
        ws.receive_json()  # status
        answer = ws.receive_json()
    assert answer["type"] == "answer"
    assert answer["grounded"] is True
    assert answer["sources"] == [{"textbook": "ဇီဝဗေဒ", "chapter": "အခန်း ၂", "page": 3}]


def test_curriculum_lists_textbooks(rag_app):
    subjects = {s["id"]: s for s in rag_app.get("/api/ai/curriculum").json()["subjects"]}
    assert subjects["biology"]["textbooks"] == ["ဇီဝဗေဒ"]
    assert subjects["physics"]["textbooks"] == []
