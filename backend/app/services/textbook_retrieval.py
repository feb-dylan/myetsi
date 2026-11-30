"""TextbookRetrievalService: question -> relevant textbook passages (plan 6.5).

Hybrid search per grade + subject + language (a Burmese question only searches Burmese
books, an English question only English books):
- dense: multilingual-e5-small cosine similarity (meaning),
- lexical: BM25 over Burmese syllables (exact terms, spelling variants),
fused with reciprocal-rank fusion. A passage is a candidate only if it is similar enough
(rag_min_similarity) or clearly matches the question's keywords, so off-topic questions
get no passages and the tutor says it did not find the answer in the textbook.

Questions that name a page ("စာမျက်နှာ ၄၅") return that page's passages directly.

The index lives in memory (a Grade 12 set of textbooks is a few thousand chunks, a few MB)
and reloads automatically when textbooks are added or removed. Phase 9 can move the dense
search into Supabase pgvector behind this same interface.
"""

import logging
import re
import threading
import time
import uuid
from dataclasses import dataclass

import numpy as np
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.models import Grade, Subject, Textbook, TextbookChunk
from app.services.rag.embedder import TextEmbedder
from app.services.rag.lexical import BM25Index

logger = logging.getLogger(__name__)

RRF_K = 60
#: A keyword match counts on its own when its BM25 score is at least this, and at least
#: this share of the best keyword score.
MIN_BM25 = 3.0
BM25_SHARE = 0.6
RELOAD_CHECK_SECONDS = 30

_PAGE_QUERY = re.compile(r"(?:စာမျက်နှာ|page|p\.)\s*([0-9၀-၉]{1,4})", re.IGNORECASE)
_MY_DIGITS = str.maketrans("၀၁၂၃၄၅၆၇၈၉", "0123456789")


@dataclass(frozen=True)
class Passage:
    chunk_id: uuid.UUID
    textbook_id: uuid.UUID
    textbook_title: str
    chapter: str | None
    page_number: int | None
    content: str
    score: float
    similarity: float | None = None


@dataclass
class _SubjectIndex:
    passages: list[Passage]
    embeddings: np.ndarray | None
    bm25: BM25Index
    titles: list[str]


class TextbookRetrievalService:
    def __init__(
        self,
        sessions: sessionmaker[Session],
        embedder: TextEmbedder | None,
        *,
        top_k: int = 4,
        min_similarity: float = 0.79,
    ):
        self.sessions = sessions
        self.embedder = embedder
        self.top_k = top_k
        self.min_similarity = min_similarity
        self._indexes: dict[tuple[int, str, str], _SubjectIndex] = {}
        self._version: tuple[int, object] | None = None
        self._checked_at = 0.0
        self._lock = threading.Lock()

    # -- index ---------------------------------------------------------------------------

    def _db_version(self, session: Session) -> tuple[int, object]:
        count, latest = session.execute(
            select(func.count(Textbook.id), func.max(Textbook.created_at))
        ).one()
        return int(count), latest

    def reload(self) -> None:
        indexes: dict[tuple[int, str, str], _SubjectIndex] = {}
        with self.sessions() as session:
            version = self._db_version(session)
            rows = session.execute(
                select(TextbookChunk, Textbook.title, Grade.level, Subject.code, Textbook.language)
                .join(Textbook, TextbookChunk.textbook_id == Textbook.id)
                .join(Grade, Textbook.grade_id == Grade.id)
                .join(Subject, Textbook.subject_id == Subject.id)
                .order_by(Textbook.title, TextbookChunk.position)
            ).all()
        grouped: dict[tuple[int, str, str], list[tuple[TextbookChunk, str]]] = {}
        for chunk, title, level, code, language in rows:
            grouped.setdefault((level, code, language or "my"), []).append((chunk, title))

        dim = self.embedder.dim if self.embedder else 0
        for key, items in grouped.items():
            passages = [
                Passage(c.id, c.textbook_id, t, c.chapter, c.page_number, c.content, 0.0)
                for c, t in items
            ]
            embeddings = None
            if self.embedder and all(c.embedding for c, _ in items):
                vectors = [np.frombuffer(c.embedding, dtype=np.float32) for c, _ in items]
                if all(v.size == dim for v in vectors):
                    embeddings = np.stack(vectors)
            indexes[key] = _SubjectIndex(
                passages=passages,
                embeddings=embeddings,
                bm25=BM25Index([p.content for p in passages], language=key[2]),
                titles=sorted({t for _, t in items}),
            )
        with self._lock:
            self._indexes = indexes
            self._version = version
            self._checked_at = time.monotonic()
        logger.info("textbook index: %d chunks in %d subjects", len(rows), len(indexes))

    def _refresh_if_changed(self) -> None:
        """Pick up textbooks added by the CLI while the server runs (cheap check)."""
        if time.monotonic() - self._checked_at < RELOAD_CHECK_SECONDS:
            return
        self._checked_at = time.monotonic()
        with self.sessions() as session:
            version = self._db_version(session)
        if version != self._version:
            self.reload()

    def textbook_titles(self, grade: int, subject: str, language: str = "my") -> list[str]:
        self._refresh_if_changed()
        index = self._indexes.get((grade, subject, language))
        return index.titles if index else []

    def has_textbooks(self, grade: int, subject: str, language: str = "my") -> bool:
        return bool(self.textbook_titles(grade, subject, language))

    # -- search --------------------------------------------------------------------------

    def retrieve_relevant_content(
        self,
        question: str,
        grade: int,
        subject: str,
        top_k: int | None = None,
        language: str = "my",
    ) -> list[Passage]:
        """Blocking (embedding runs on the CPU): call from a worker thread."""
        self._refresh_if_changed()
        index = self._indexes.get((grade, subject, language))
        if index is None or not question.strip():
            return []
        k = top_k or self.top_k

        page = _PAGE_QUERY.search(question)
        if page:
            number = int(page.group(1).translate(_MY_DIGITS))
            on_page = [p for p in index.passages if p.page_number == number]
            if on_page:
                return [_with_score(p, 1.0) for p in on_page[:k]]

        lexical = index.bm25.scores(question)
        dense = None
        if self.embedder is not None and index.embeddings is not None:
            dense = index.embeddings @ self.embedder.embed_query(question)

        best_lexical = float(lexical.max()) if lexical.size else 0.0
        keyword_hit = (lexical >= MIN_BM25) & (lexical >= BM25_SHARE * best_lexical)
        candidates = keyword_hit if dense is None else keyword_hit | (dense >= self.min_similarity)
        if not candidates.any():
            return []

        fused = np.zeros(len(index.passages), dtype=np.float64)
        for scores in (lexical, dense):
            if scores is None:
                continue
            ranks = np.empty(len(scores), dtype=np.int64)
            ranks[np.argsort(-scores, kind="stable")] = np.arange(len(scores))
            fused += 1.0 / (RRF_K + ranks + 1)
        fused[~candidates] = -1.0

        order = [int(i) for i in np.argsort(-fused, kind="stable")[:k] if fused[i] > 0]
        return [
            _with_score(
                index.passages[i], float(fused[i]), None if dense is None else float(dense[i])
            )
            for i in order
        ]


def _with_score(passage: Passage, score: float, similarity: float | None = None) -> Passage:
    return Passage(
        passage.chunk_id,
        passage.textbook_id,
        passage.textbook_title,
        passage.chapter,
        passage.page_number,
        passage.content,
        score,
        similarity,
    )
