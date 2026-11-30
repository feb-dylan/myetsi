"""Manage the textbooks the AI tutor can use (plan Phase 6).

Usage (from backend/):
    python -m scripts.textbooks add content/biology12.pdf --grade 12 --subject biology
        --title "ဇီဝဗေဒ အတန်း ၁၂" --author "..." --edition "2024" --page-offset 0
    python -m scripts.textbooks add content/sample/biology_notes.md --grade 12
        --subject biology --title "MyETSI sample notes"
    python -m scripts.textbooks list
    python -m scripts.textbooks delete <textbook-id>
    python -m scripts.textbooks reembed           # after changing the embedding model

Only add legally obtained, authorized materials. Files: PDF (with a text layer, or scanned
with Tesseract OCR installed), or UTF-8 .txt/.md (`# Chapter` headings, `<!-- page 12 -->`).

--page-offset: printed page number = PDF page number + offset. If PDF page 5 shows the
printed number 1, use --page-offset -4.

The running server picks up changes within about 30 seconds.
"""

import argparse
import sys
import uuid
from pathlib import Path

from app.core.config import get_settings
from app.core.curriculum import SUBJECTS, SUPPORTED_GRADES
from app.db.database import session_scope
from app.db.migrate import upgrade_to_head
from app.services.document_processing import DocumentError, ocr_available
from app.services.rag.embedder import build_embedder
from app.services.textbook_ingestion import (
    delete_textbook,
    ingest_textbook,
    list_textbooks,
    reembed_all,
)


def _embedder():
    settings = get_settings()
    return build_embedder(settings.embedding_engine, settings.embedding_model_path)


def cmd_add(args: argparse.Namespace) -> int:
    path = Path(args.file)
    if not path.is_file():
        print(f"File not found: {path}", file=sys.stderr)
        return 1
    if path.suffix.lower() == ".pdf" and not args.no_ocr:
        state = "available" if ocr_available() else "not installed (scanned pages are skipped)"
        print(f"OCR (Tesseract, Burmese): {state}", file=sys.stderr)
    with session_scope() as session:
        try:
            result = ingest_textbook(
                session,
                path,
                grade=args.grade,
                subject=args.subject,
                title=args.title,
                author=args.author,
                edition=args.edition,
                page_offset=args.page_offset,
                ocr=False if args.no_ocr else None,
                embedder=_embedder(),
                language=args.language,
            )
        except DocumentError as exc:
            print(f"Not added: {exc}", file=sys.stderr)
            return 1
    doc = result.document
    print(f"Added {result.textbook_id} (language: {result.language})")
    print(f"  pages: {doc.pages_with_text}/{doc.pages_total} with text, {doc.pages_ocr} via OCR")
    if doc.skipped_pages:
        shown = ", ".join(map(str, doc.skipped_pages[:20]))
        more = "..." if len(doc.skipped_pages) > 20 else ""
        print(f"  skipped (no text): PDF pages {shown}{more}")
    print(f"  chunks: {result.chunks}")
    chapters = sorted({c.chapter for c in doc.chunks if c.chapter})
    example = f" (e.g. {chapters[0]})" if chapters else ""
    print(f"  chapters detected: {len(chapters)}{example}")
    return 0


def cmd_list(_: argparse.Namespace) -> int:
    with session_scope() as session:
        books = list_textbooks(session)
    if not books:
        print("No textbooks yet.")
    for b in books:
        flag = "" if b.embedded else "  [no embeddings: keyword search only]"
        print(
            f"{b.id}  G{b.grade} {b.subject:<12} [{b.language}] {b.title}  "
            f"({b.chunks} chunks, {b.pages} pages){flag}"
        )
    return 0


def cmd_delete(args: argparse.Namespace) -> int:
    with session_scope() as session:
        ok = delete_textbook(session, uuid.UUID(args.id))
    print("Deleted." if ok else "No textbook with that id.")
    return 0 if ok else 1


def cmd_reembed(_: argparse.Namespace) -> int:
    embedder = _embedder()
    if embedder is None:
        print("EMBEDDING_ENGINE=none: nothing to do.", file=sys.stderr)
        return 1
    with session_scope() as session:
        n = reembed_all(session, embedder)
    print(f"Re-embedded {n} chunks with {embedder.name}.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)

    add = sub.add_parser("add", help="add a textbook or notes file")
    add.add_argument("file")
    add.add_argument("--grade", type=int, required=True, choices=SUPPORTED_GRADES)
    add.add_argument("--subject", required=True, choices=list(SUBJECTS))
    add.add_argument("--title", required=True)
    add.add_argument("--author")
    add.add_argument("--edition")
    add.add_argument("--page-offset", type=int, default=0)
    add.add_argument("--no-ocr", action="store_true", help="never OCR scanned pages")
    add.add_argument(
        "--language", choices=["my", "en"], help="book language (default: detected from text)"
    )
    add.set_defaults(func=cmd_add)

    sub.add_parser("list", help="list textbooks").set_defaults(func=cmd_list)
    delete = sub.add_parser("delete", help="remove a textbook and its chunks")
    delete.add_argument("id")
    delete.set_defaults(func=cmd_delete)
    sub.add_parser("reembed", help="recompute all embeddings").set_defaults(func=cmd_reembed)

    args = parser.parse_args()
    upgrade_to_head()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
