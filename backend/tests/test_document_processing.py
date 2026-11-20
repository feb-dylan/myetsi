from pathlib import Path

import pytest

from app.services.document_processing import (
    MAX_CHUNK_CHARS,
    DocumentError,
    Page,
    chunk_pages,
    detect_chapter,
    normalize_text,
    process_document,
    read_text_document,
    zawgyi_probability,
)

SAMPLE = Path(__file__).parent.parent / "content" / "sample" / "biology_notes.md"


def test_normalize_text():
    assert normalize_text("  a  b\r\n\n\n\nc­ ") == "a b\n\nc"
    assert normalize_text("photo-\nsynthesis") == "photosynthesis"
    assert normalize_text("é") == "é"


@pytest.mark.parametrize(
    ("text", "chapter"),
    [
        ("မာတိကာ\nအခန်း ၃ ဆဲလ်\nစာသား", "အခန်း ၃ ဆဲလ်"),
        ("Chapter 4 Force and Motion", "Chapter 4 Force and Motion"),
        ("သင်ခန်းစာ (၂) အက်ဆစ်", "သင်ခန်းစာ (၂) အက်ဆစ်"),
        ("ဤစာကြောင်းတွင် အခန်း မပါ", None),
    ],
)
def test_detect_chapter(text, chapter):
    assert detect_chapter(text) == chapter


def test_markdown_reader_uses_headings_and_page_markers():
    pages = read_text_document("# အခန်း ၁\n<!-- page 12 -->\nပထမ\n<!-- page ၁၃ -->\nဒုတိယ")
    assert [(p.chapter, p.number, p.text) for p in pages] == [
        ("အခန်း ၁", 12, "ပထမ"),
        ("အခန်း ၁", 13, "ဒုတိယ"),
    ]


def test_chunks_never_cross_pages_and_respect_size():
    sentence = "ဤသည် စမ်းသပ်ရန် စာကြောင်း တစ်ကြောင်း ဖြစ်ပါသည်။ "
    pages = [Page(5, sentence * 40, "အခန်း ၁"), Page(6, sentence * 3)]
    chunks = chunk_pages(pages)
    assert {c.page_number for c in chunks} == {5, 6}
    assert all(len(c.content) <= MAX_CHUNK_CHARS * 1.3 for c in chunks)
    assert all(c.chapter == "အခန်း ၁" for c in chunks)  # chapter carries to the next page
    assert [c.position for c in chunks] == list(range(len(chunks)))


def test_chunks_overlap_by_one_sentence():
    sentences = [f"စာကြောင်း နံပါတ် {i} ဖြစ်ပြီး ရှင်းလင်းချက် အနည်းငယ် ပါသည်။" for i in range(40)]
    chunks = chunk_pages([Page(1, " ".join(sentences))])
    assert len(chunks) > 1
    last_sentence_of_first = chunks[0].content.split("။")[-2].strip()
    assert last_sentence_of_first in chunks[1].content


def test_long_text_without_punctuation_is_still_split():
    chunks = chunk_pages([Page(1, "စကားလုံး " * 400)])
    assert len(chunks) > 1
    assert all(len(c.content) <= MAX_CHUNK_CHARS for c in chunks)


def test_process_sample_document():
    document = process_document(SAMPLE)
    assert document.pages_total == 4
    assert len(document.sha256) == 64
    assert {c.page_number for c in document.chunks} == {1, 2, 3, 4}
    assert document.chunks[-1].chapter.startswith("အခန်း ၂")


def test_zawgyi_is_rejected(tmp_path):
    # "မင်္ဂလာပါ" typed with a Zawgyi font (visual order, Zawgyi-only code points).
    zawgyi = "မဂၤလာပါ ျမန္မာ ႏိုင္ငံ " * 10
    assert zawgyi_probability(zawgyi) > 0.95
    assert zawgyi_probability("မင်္ဂလာပါ မြန်မာ နိုင်ငံ " * 10) < 0.05
    path = tmp_path / "zawgyi.txt"
    path.write_text(zawgyi, encoding="utf-8")
    with pytest.raises(DocumentError, match="Zawgyi"):
        process_document(path)


@pytest.mark.parametrize(
    ("name", "content", "message"),
    [
        ("book.docx", b"x", "Unsupported"),
        ("empty.md", b"   \n\n", "No text"),
        ("latin1.txt", "café".encode("latin-1"), "UTF-8"),
    ],
)
def test_unusable_files(tmp_path, name, content, message):
    path = tmp_path / name
    path.write_bytes(content)
    with pytest.raises(DocumentError, match=message):
        process_document(path)


def _blank_pdf(path: Path, pages: int) -> Path:
    import pypdfium2 as pdfium

    pdf = pdfium.PdfDocument.new()
    for _ in range(pages):
        pdf.new_page(595, 842).close()
    pdf.save(str(path))
    pdf.close()
    return path


def test_pdf_pages_use_the_page_offset(tmp_path):
    from app.services.document_processing import read_pdf

    pages = read_pdf(_blank_pdf(tmp_path / "book.pdf", 3), page_offset=-1, ocr=False)
    assert [p.number for p in pages] == [0, 1, 2]


def test_scanned_pdf_without_ocr_is_refused(tmp_path):
    # Pages without a text layer (like a scan) and no OCR: nothing usable.
    with pytest.raises(DocumentError, match="scanned PDF"):
        process_document(_blank_pdf(tmp_path / "scan.pdf", 2), ocr=False)


def test_broken_pdf(tmp_path):
    path = tmp_path / "broken.pdf"
    path.write_bytes(b"%PDF-1.4 not really")
    with pytest.raises(DocumentError, match="Cannot open"):
        process_document(path, ocr=False)
