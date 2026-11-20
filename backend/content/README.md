# Textbook content

Put the textbooks the AI tutor should use here, then add them with:

```powershell
cd backend
.venv\Scripts\activate
python -m scripts.textbooks add content\<file> --grade 12 --subject biology --title "<title read aloud in citations>"
python -m scripts.textbooks list
```

- **Only legally obtained, authorized materials** (plan 6.1). Everything in this folder except
  this README and `sample/` is gitignored: textbook files are never committed.
- **PDF**: needs a text layer. Scanned PDFs need Tesseract OCR with Burmese data (`mya`). Use
  `--page-offset` so cited page numbers match the printed ones. Printed page = PDF page + offset.
- **Text / Markdown** (UTF-8, Myanmar Unicode): `# Chapter title` lines set the chapter and
  `<!-- page 45 -->` sets the printed page of the text that follows.
- **Zawgyi** documents are rejected. Convert them to Unicode first.

`sample/` holds short notes written for testing the pipeline. They are **not** official
textbooks and must not be presented as such.
