"""Build the teammate handover bundle (zip): sanitized database + books + setup file.

Run from backend/:  python -m scripts.make_handoff_bundle

The live database holds summaries, quizzes and textbook embeddings (expensive to
regenerate: they cost AI quota) next to user accounts and chat history (private).
So the bundle gets a *copy* with every user-data row deleted and the file vacuumed;
the live database is never touched. Model weights (~1 GB) are not included: the
teammate's agent downloads them with scripts.download_models. Neither is
backend/.env: she uses her own API key.
"""

import shutil
import sqlite3
import zipfile
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
REPO_DIR = BACKEND_DIR.parent
STAGING = REPO_DIR / "handoff" / "myetsi-teammate-bundle"
ZIP_PATH = REPO_DIR / "handoff" / "myetsi-teammate-bundle.zip"

# Everything a student owns: removed from the bundle copy, verified empty afterwards.
USER_TABLES = (
    "messages",
    "conversations",
    "learning_sessions",
    "auth_sessions",
    "quiz_attempts",
    "study_progress",
    "student_profiles",
    "users",
)
# The expensive-to-regenerate part: must survive sanitizing.
KEEP_TABLES = ("textbooks", "textbook_chunks", "textbook_parts", "quiz_questions")


def sanitized_db_copy(source: Path, target: Path) -> dict[str, int]:
    """Copy the database, strip user data from the copy, vacuum, and verify counts."""
    target.parent.mkdir(parents=True, exist_ok=True)
    src = sqlite3.connect(f"file:{source}?mode=ro", uri=True)
    dst = sqlite3.connect(target)
    try:
        src.backup(dst)
        for table in USER_TABLES:
            dst.execute(f"DELETE FROM {table}")
        dst.commit()
        dst.execute("VACUUM")  # physically drop the deleted pages (data + hashes gone)
        counts = {
            t: dst.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
            for t in USER_TABLES + KEEP_TABLES
        }
    finally:
        dst.close()
        src.close()
    leaked = {t: n for t, n in counts.items() if t in USER_TABLES and n}
    missing = {t: n for t, n in counts.items() if t in KEEP_TABLES and n == 0}
    if leaked:
        raise RuntimeError(f"User data survived sanitizing, bundle aborted: {leaked}")
    if missing:
        raise RuntimeError(f"Expected study data missing, bundle aborted: {missing}")
    return counts


def copy_tree(source: Path, target: Path) -> int:
    """Copy a directory tree; returns the number of files copied."""
    if not source.is_dir():
        return 0
    shutil.copytree(source, target, dirs_exist_ok=True)
    return sum(1 for p in target.rglob("*") if p.is_file())


def main() -> None:
    source_db = BACKEND_DIR / "data" / "myetsi.db"
    if not source_db.is_file():
        raise SystemExit(f"Live database not found: {source_db}")

    if STAGING.exists():
        shutil.rmtree(STAGING)
    STAGING.mkdir(parents=True)

    counts = sanitized_db_copy(source_db, STAGING / "myetsi.db")
    n_content = copy_tree(BACKEND_DIR / "content", STAGING / "content")
    n_tessdata = copy_tree(BACKEND_DIR / "models" / "tessdata_best", STAGING / "tessdata_best")
    n_louis = copy_tree(BACKEND_DIR / "models" / "liblouis-3.40.0", STAGING / "liblouis-3.40.0")
    shutil.copy(REPO_DIR / "TEAMMATE_SETUP.md", STAGING / "TEAMMATE_SETUP.md")
    (STAGING / "BUNDLE-README.txt").write_text(
        "MyETSI teammate bundle - read TEAMMATE_SETUP.md first (give it to your AI agent).\n"
        "\n"
        "myetsi.db        Sanitized database: textbooks, chunks, summaries and quizzes\n"
        "                  are kept; accounts, chat history and sessions were removed.\n"
        "content/          Textbook source files (put them in backend/content/).\n"
        "tessdata_best/    OCR language data (backend/models/).\n"
        "liblouis-3.40.0/  Braille tables (backend/models/).\n"
        "\n"
        "Not included on purpose: model weights (~1 GB, downloaded by\n"
        "scripts.download_models), and .env API keys (use your own SEA-LION key).\n",
        encoding="utf-8",
    )

    ZIP_PATH.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(ZIP_PATH, "w", zipfile.ZIP_DEFLATED) as zf:
        for path in sorted(STAGING.rglob("*")):
            if path.is_file():
                zf.write(path, path.relative_to(STAGING))

    print(f"sanitized db: {counts}")
    print(f"content files: {n_content}, tessdata files: {n_tessdata}, liblouis files: {n_louis}")
    print(f"bundle: {ZIP_PATH} ({ZIP_PATH.stat().st_size / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()
