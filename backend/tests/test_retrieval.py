"""Ingestion + retrieval against a temporary SQLite database, with a fake embedder."""

from pathlib import Path

import numpy as np
import pytest
from sqlalchemy.orm import sessionmaker

from app.db.database import make_engine
from app.db.seed import ensure_curriculum
from app.models import Base
from app.services.document_processing import DocumentError
from app.services.rag.embedder import TextEmbedder
from app.services.rag.lexical import BM25Index, tokenize
from app.services.textbook_ingestion import delete_textbook, ingest_textbook, list_textbooks
from app.services.textbook_retrieval import TextbookRetrievalService

SAMPLES = Path(__file__).parent.parent / "content" / "sample"

TOPICS = {
    "photosynthesis": ("အလင်းဓာတ်ပေါင်းဖွဲ့", "အစာ", "နေရောင်ခြည်"),
    "cell": ("ဆဲလ်", "မိုက်တိုစစ်", "mitosis"),
    "acid": ("အက်ဆစ်", "pH"),
}


class TopicEmbedder(TextEmbedder):
    """Deterministic fake: one dimension per topic keyword group, plus a constant."""

    name = "fake-embedder"
    dim = len(TOPICS) + 1

    def _vector(self, text: str) -> np.ndarray:
        v = np.array(
            [float(any(k in text for k in words)) for words in TOPICS.values()] + [0.3],
            dtype=np.float32,
        )
        return v / np.linalg.norm(v)

    def embed_passages(self, texts):
        return np.stack([self._vector(t) for t in texts])

    def embed_query(self, text):
        return self._vector(text)


@pytest.fixture
def db(tmp_path):
    engine = make_engine(f"sqlite:///{(tmp_path / 'test.db').as_posix()}")
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    with factory.begin() as session:
        ensure_curriculum(session)
    return factory


def add(db, name, subject, title, embedder):
    with db.begin() as session:
        return ingest_textbook(
            session, SAMPLES / name, grade=12, subject=subject, title=title, embedder=embedder
        )


@pytest.fixture
def service(db):
    embedder = TopicEmbedder()
    add(db, "biology_notes.md", "biology", "Bio notes", embedder)
    add(db, "chemistry_notes.md", "chemistry", "Chem notes", embedder)
    svc = TextbookRetrievalService(db, embedder, top_k=2, min_similarity=0.9)
    svc.reload()
    return svc


def test_tokenize_drops_question_particles():
    tokens = tokenize("အလင်းဓာတ်ပေါင်းဖွဲ့ခြင်းဆိုတာဘာလဲ")
    assert "လဲ" not in tokens and "ဘာ" not in tokens
    assert "အလင်း" in tokens


def test_bm25_ranks_matching_document_first():
    index = BM25Index(["ဆဲလ် နျူကလိယ", "အက်ဆစ် pH ၇ အောက်", "ရေ ဟိုက်ဒရိုဂျင်"])
    scores = index.scores("အက်ဆစ်ရဲ့ pH")
    assert int(np.argmax(scores)) == 1


def test_retrieves_the_right_page(service):
    passages = service.retrieve_relevant_content("အလင်းဓာတ်ပေါင်းဖွဲ့ခြင်းဆိုတာဘာလဲ", 12, "biology")
    assert passages
    assert passages[0].page_number in (3, 4)
    assert passages[0].chapter.startswith("အခန်း ၂")
    assert passages[0].textbook_title == "Bio notes"
    assert len(passages) <= 2


def test_subjects_are_separate(service):
    passages = service.retrieve_relevant_content("အက်ဆစ်ရဲ့ pH", 12, "biology")
    assert all(p.textbook_title == "Bio notes" for p in passages)


def test_off_topic_question_gets_nothing(service):
    assert service.retrieve_relevant_content("ပုဂံခေတ်ကို ဘယ်သူ တည်ထောင်ခဲ့လဲ", 12, "biology") == []


def test_subject_without_textbook(service):
    assert not service.has_textbooks(12, "physics")
    assert service.retrieve_relevant_content("အား ဆိုတာ ဘာလဲ", 12, "physics") == []
    assert service.textbook_titles(12, "biology") == ["Bio notes"]


@pytest.mark.parametrize("question", ["စာမျက်နှာ ၂ မှာ ဘာရေးထားလဲ", "what is on page 2"])
def test_page_lookup(service, question):
    passages = service.retrieve_relevant_content(question, 12, "biology")
    assert [p.page_number for p in passages] == [2]


def test_keyword_only_without_embedder(db):
    add(db, "chemistry_notes.md", "chemistry", "Chem notes", None)
    svc = TextbookRetrievalService(db, None)
    svc.reload()
    passages = svc.retrieve_relevant_content("အက်ဆစ်ကို ရေနဲ့ ဘယ်လို ရောရမလဲ", 12, "chemistry")
    assert passages and passages[0].page_number == 2
    assert passages[0].similarity is None


def test_duplicate_and_unknown_subject_are_rejected(db):
    add(db, "biology_notes.md", "biology", "Bio", None)
    with pytest.raises(DocumentError, match="already"):
        add(db, "biology_notes.md", "biology", "Bio again", None)
    with pytest.raises(DocumentError, match="Unknown"):
        add(db, "chemistry_notes.md", "history", "X", None)


def test_list_and_delete(db, service):
    with db.begin() as session:
        books = list_textbooks(session)
    assert [(b.subject, b.chunks, b.embedded) for b in books] == [
        ("biology", 4, True),
        ("chemistry", 2, True),
    ]
    with db.begin() as session:
        assert delete_textbook(session, books[0].id)
    service.reload()
    assert not service.has_textbooks(12, "biology")


def test_index_reloads_when_textbooks_change(db):
    svc = TextbookRetrievalService(db, None)
    svc.reload()
    assert not svc.has_textbooks(12, "biology")
    add(db, "biology_notes.md", "biology", "Bio", None)
    svc._checked_at = 0  # skip the 30 s wait
    assert svc.has_textbooks(12, "biology")
