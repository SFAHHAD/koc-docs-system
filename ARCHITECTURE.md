# KOC Union Documents – Architecture

## Design principles

1. **Content-based linking** – Links are derived from document content (references, topics), not filenames.
2. **Extraction layers** – Text from PDFs: pdfplumber → PyMuPDF → Tesseract → EasyOCR.
3. **Metadata from content** – Subject, date, details come from document text only.
4. **Layered AI** – AI used only when pattern-based extraction is insufficient.

---

## Components

| Module | Role |
|--------|------|
| `api.py` | FastAPI backend, REST API, static files |
| `config.py` | Paths, AI config, PDF folder |
| `database.py` | SQLite + FTS5, schema, indexes |
| `pdf_extractor.py` | PDF text, tables, metadata, referenced doc numbers |
| `ai_service.py` | Gemini analysis, subject extraction |
| `collection_processor.py` | Full corpus processing, content-based linking |
| `auto_processor.py` | Import pipeline, AI analysis, auto-links |

---

## Linking logic

1. **References** – `extract_referenced_doc_numbers()` finds quoted document numbers in text and links to matching docs.
2. **Topic** – Documents sharing the same subject(s) are linked.
3. **Sequence** – Used only when no reference or topic links exist.

---

## Data flow

```
PDFs → extract_pdf_content() → text + tables
  → extract_metadata_from_text() → subject, date, details
  → extract_referenced_doc_numbers() → doc refs for linking
  → AI (if needed) → refined subject/details
  → DB (documents, document_content, document_links, subjects)
```

---

## API

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/documents` | GET | List docs (search, filters) |
| `/api/documents/{id}` | GET | Doc detail |
| `/api/graph` | GET | Link graph data |
| `/api/collection/process` | POST | Full collection processing |
| `/api/status` | GET | AI status, doc count, last run |
| `/api/health` | GET | Health check |

---

## OCR

- **Scanned PDFs**: If extracted text < 50 chars, OCR is used.
- **Tesseract**: Optional, `ara+eng`.
- **EasyOCR**: Fallback, no extra install; uses PyTorch (first run downloads models).
