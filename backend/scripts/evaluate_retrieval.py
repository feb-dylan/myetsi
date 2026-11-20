"""Check textbook retrieval on your own questions (plan 6.4/6.5 evaluation).

Usage (from backend/), after adding textbooks with scripts.textbooks:
    python -m scripts.evaluate_retrieval eval_retrieval/questions.csv

CSV (UTF-8) columns: subject, question, page
    page = the printed page that answers the question, or empty if the textbook does
    NOT contain the answer (then the best result is that nothing is returned).

Reports, per question, the pages returned and their similarity, plus overall:
- hit@1 / hit@k: the right page is the first / among the returned passages,
- correct "not found" for questions the textbook does not cover.
Use it to tune RAG_MIN_SIMILARITY in .env.
"""

import argparse
import csv
import sys
from pathlib import Path

from app.core.config import get_settings
from app.db.database import get_sessionmaker
from app.db.migrate import upgrade_to_head
from app.services.rag.embedder import build_embedder
from app.services.textbook_retrieval import TextbookRetrievalService


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("csv", type=Path)
    parser.add_argument("--grade", type=int, default=12)
    parser.add_argument("--min-similarity", type=float, default=None)
    args = parser.parse_args()

    settings = get_settings()
    upgrade_to_head()
    service = TextbookRetrievalService(
        get_sessionmaker(),
        build_embedder(settings.embedding_engine, settings.embedding_model_path),
        top_k=settings.rag_top_k,
        min_similarity=args.min_similarity or settings.rag_min_similarity,
    )
    service.reload()

    with open(args.csv, encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    hit1 = hitk = answerable = correct_none = unanswerable = 0
    for row in rows:
        expected = int(row["page"]) if row.get("page", "").strip() else None
        passages = service.retrieve_relevant_content(row["question"], args.grade, row["subject"])
        pages = [p.page_number for p in passages]
        sims = ["-" if p.similarity is None else f"{p.similarity:.2f}" for p in passages]
        if expected is None:
            unanswerable += 1
            ok = not passages
            correct_none += ok
        else:
            answerable += 1
            ok = expected in pages
            hit1 += bool(pages) and pages[0] == expected
            hitk += ok
        mark = "OK " if ok else "MISS"
        question = row["question"][:40]
        print(f"{mark} [{row['subject']}] {question}  expected={expected} got={pages} sim={sims}")

    print()
    if answerable:
        print(f"hit@1 {hit1}/{answerable}  hit@{settings.rag_top_k} {hitk}/{answerable}")
    if unanswerable:
        print(f"correct 'not found' {correct_none}/{unanswerable}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
