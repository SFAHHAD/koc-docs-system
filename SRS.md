# Software Requirements Specification (SRS)

## KOC Union Documents System
### نظام إدارة وثائق اتحاد KOC الذكي

**Version:** 1.0  
**Date:** 2025-02-12  
**Status:** Final

---

## 1. Introduction

### 1.1 Purpose

This Software Requirements Specification (SRS) defines the functional and non-functional requirements for the KOC Union Documents System—an intelligent, AI-powered document management solution for the Kuwait Oil Company Union. The system enables automated import, analysis, linking, and search of PDF documents with Arabic-language support.

### 1.2 Scope

The system is designed for **local deployment** on a single workstation. It processes PDF documents from a configured folder, extracts text and metadata, applies AI analysis, and provides a web-based interface for search, exploration, and export. The primary language of the user interface and content is **Arabic** (98%+).

**In Scope:**
- PDF import and text extraction (including OCR for scanned documents)
- AI-based document analysis (subject, summary, classification)
- Content-based document linking (references, topics, sequence)
- Full-text and semantic search
- Subject taxonomy management
- Export to CSV, Word, Excel
- Backup and restore
- PWA support for local installation

**Out of Scope:**
- Multi-user authentication and role-based access control
- Cloud deployment
- Real-time collaboration

### 1.3 Definitions and Acronyms

| Term | Definition |
|------|------------|
| **KOC** | Kuwait Oil Company |
| **AI** | Artificial Intelligence |
| **OCR** | Optical Character Recognition |
| **FTS** | Full-Text Search |
| **PWA** | Progressive Web Application |
| **TF-IDF** | Term Frequency–Inverse Document Frequency |

### 1.4 References

- IEEE 830-1998: Recommended Practice for Software Requirements Specifications
- `README.md`, `ARCHITECTURE.md` — Project documentation

---

## 2. Overall Description

### 2.1 Product Perspective

The system operates as a **standalone web application**:
- **Backend:** Python FastAPI server
- **Database:** SQLite with FTS5
- **Frontend:** Single-page application (SPA) with RTL Arabic UI
- **AI:** Gemini API (optional)

### 2.2 Product Functions (Summary)

| Function | Description |
|----------|-------------|
| Document Import | Scan PDF folder, extract text, store in DB |
| AI Analysis | Subject, details, document type (memo/meeting/report) |
| Content Linking | Links from references, shared topics, date sequence |
| Search | Full-text and semantic (OR-expanded) search |
| Subject Taxonomy | Categorize documents by subjects; filter by subject |
| Similar Documents | Find similar docs by links + ML content similarity |
| Sequence Graph | Visualize document links; order by date/content |
| AI Chat | Q&A over corpus |
| Export | CSV, Word, Excel, unified text |
| Backup/Restore | Database backup and restore |

### 2.3 User Classes

| User Class | Description |
|------------|-------------|
| **Primary User** | Single operator managing documents locally |
| **Implicit** | No multi-user; single workstation usage |

### 2.4 Operating Environment

- **OS:** Windows, Linux, macOS
- **Runtime:** Python 3.9+
- **Browser:** Modern browsers (Chrome, Firefox, Edge, Safari)
- **Network:** Localhost only (127.0.0.1) by default

### 2.5 Design Constraints

1. **AI:** Gemini API (key from UI or env)
2. **Arabic-first:** UI and AI outputs primarily in Arabic
3. **Content-based logic:** Linking and ordering based on content, not filenames

---

## 3. Functional Requirements

### 3.1 Document Management

| ID | Requirement | Priority |
|----|-------------|----------|
| FR-DM-01 | The system SHALL import PDF files from a configurable folder (`pdf_folder` in config.yaml) | High |
| FR-DM-02 | The system SHALL extract text using layers: pdfplumber → PyMuPDF → Tesseract → EasyOCR | High |
| FR-DM-03 | The system SHALL extract metadata (subject, date, details) from document content | High |
| FR-DM-04 | The system SHALL support document types: memo, meeting, report | Medium |
| FR-DM-05 | The system SHALL store document number from content (primary) or filename (fallback) | High |
| FR-DM-06 | The system SHALL allow manual update of subject and details | Medium |
| FR-DM-07 | The system SHALL support re-scanning a single document | Medium |

### 3.2 AI Analysis

| ID | Requirement | Priority |
|----|-------------|----------|
| FR-AI-01 | The system SHALL analyze documents using AI when pattern extraction is insufficient | High |
| FR-AI-02 | The system SHALL support Gemini API for AI | High |
| FR-AI-03 | The system SHALL produce AI outputs in Arabic | High |
| FR-AI-04 | The system SHALL extract 2–7 topics per document for taxonomy | Medium |
| FR-AI-05 | The system SHALL generate corpus summary in Arabic | Medium |
| FR-AI-06 | The system SHALL provide AI chat over corpus | Medium |
| FR-AI-07 | (Reserved) | Low |

### 3.3 Document Linking

| ID | Requirement | Priority |
|----|-------------|----------|
| FR-LK-01 | The system SHALL link documents based on referenced document numbers in text | High |
| FR-LK-02 | The system SHALL link documents sharing the same subject/topic | High |
| FR-LK-03 | The system SHALL create sequence links by document date (content-based) | High |
| FR-LK-04 | The system SHALL NOT rely on filename for linking logic | High |
| FR-LK-05 | The system SHALL suggest topic links via AI and allow manual apply | Medium |
| FR-LK-06 | The system SHALL allow manual creation and deletion of links | Medium |

### 3.4 Search and Filtering

| ID | Requirement | Priority |
|----|-------------|----------|
| FR-SR-01 | The system SHALL provide full-text search over documents and items | High |
| FR-SR-02 | The system SHALL support semantic search (OR expansion for multi-word queries) | Medium |
| FR-SR-03 | The system SHALL filter by document type, subject text, and subject taxonomy | High |
| FR-SR-04 | The system SHALL sort by date, doc_number, filename, subject, id | Medium |

### 3.5 Subject Taxonomy

| ID | Requirement | Priority |
|----|-------------|----------|
| FR-SB-01 | The system SHALL maintain a subjects table with optional parent_id | Medium |
| FR-SB-02 | The system SHALL map documents to subjects (many-to-many) | High |
| FR-SB-03 | The system SHALL allow filtering documents by subject from sidebar | High |
| FR-SB-04 | The system SHALL display document count per subject | Medium |
| FR-SB-05 | The system SHALL allow assign/unassign subjects from document detail | High |

### 3.6 Similar Documents

| ID | Requirement | Priority |
|----|-------------|----------|
| FR-SM-01 | The system SHALL find similar documents via document_links and document_subjects | High |
| FR-SM-02 | The system SHALL supplement with ML content similarity (TF-IDF) when link results are few | Medium |

### 3.7 User Interface

| ID | Requirement | Priority |
|----|-------------|----------|
| FR-UI-01 | The system SHALL provide a dashboard with KPIs and recent documents | High |
| FR-UI-02 | The system SHALL provide tabs: Dashboard, AI Chat, Documents, Clusters, Suggestions, Graph, Timeline | High |
| FR-UI-03 | The system SHALL support table and card view for documents | Medium |
| FR-UI-04 | The system SHALL support light/dark theme with persistence | Medium |
| FR-UI-05 | The system SHALL display link graph (sequence) with nodes ordered by date/doc_number | Medium |
| FR-UI-06 | The system SHALL be RTL and Arabic-first | High |
| FR-UI-07 | The system SHALL provide PWA manifest and service worker | Low |

### 3.8 Export and Backup

| ID | Requirement | Priority |
|----|-------------|----------|
| FR-EX-01 | The system SHALL export documents to CSV | High |
| FR-EX-02 | The system SHALL export documents to Word (.docx) | Medium |
| FR-EX-03 | The system SHALL export documents to Excel (.xlsx) | Medium |
| FR-EX-04 | The system SHALL export unified text (by topic or sequence) | Medium |
| FR-BK-01 | The system SHALL create database backups on demand | High |
| FR-BK-02 | The system SHALL list backups and allow restore | Medium |

### 3.9 Settings and Configuration

| ID | Requirement | Priority |
|----|-------------|----------|
| FR-CF-01 | The system SHALL read configuration from config.yaml | High |
| FR-CF-02 | The system SHALL allow UI-based settings: Gemini API key | Medium |
| FR-CF-03 | The system SHALL display PDF folder path and add-documents guidance | Medium |

---

## 4. Non-Functional Requirements

### 4.1 Performance

| ID | Requirement |
|----|-------------|
| NFR-PF-01 | Full-text search SHALL return results within 2 seconds for typical corpus (< 500 docs) |
| NFR-PF-02 | Collection processing SHALL report progress and ETA |
| NFR-PF-03 | UI SHALL remain responsive during background processing |

### 4.2 Usability

| ID | Requirement |
|----|-------------|
| NFR-US-01 | Interface SHALL be intuitive for Arabic-speaking users |
| NFR-US-02 | Error messages SHALL be in Arabic where applicable |
| NFR-US-03 | Keyboard shortcut Esc SHALL close modals |

### 4.3 Reliability

| ID | Requirement |
|----|-------------|
| NFR-RL-01 | Database SHALL use WAL mode for concurrent access |
| NFR-RL-02 | System SHALL tolerate AI unavailability and degrade gracefully |

### 4.4 Security

| ID | Requirement |
|----|-------------|
| NFR-SC-01 | Server SHALL bind to localhost by default |
| NFR-SC-02 | API keys SHALL NOT be exposed in client-side code |

---

## 5. Data Requirements

### 5.1 Main Entities

| Entity | Description |
|--------|-------------|
| **documents** | id, filename, doc_number, doc_type, subject, details, date_added, document_date |
| **document_content** | document_id, extracted_text, tables_json |
| **document_items** | id, document_id, item_index, subject, doc_type, document_date, details, extracted_text |
| **document_links** | id, source_id, target_id, link_type, notes |
| **subjects** | id, name, parent_id |
| **document_subjects** | document_id, subject_id |
| **action_log** | action, details, entity_type, entity_id, created_at |

### 5.2 Link Types

- `references` — from cited document numbers in text
- `topic` — shared subject
- `sequence` — chronological order from content date
- `related` — manual link

---

## 6. External Interfaces

### 6.1 API (REST)

| Endpoint | Method | Description |
|----------|--------|-------------|
| /api/documents | GET | List documents (search, subject_id, doc_type, subject, sort, semantic) |
| /api/items | GET | List items/correspondences (same filters) |
| /api/documents/{id} | GET | Document detail |
| /api/documents/{id}/pdf | GET | Serve PDF file |
| /api/documents/{id} | POST | Update document |
| /api/documents/{id}/rescan | POST | Re-analyze document |
| /api/documents/{id}/similar | GET | Similar documents |
| /api/documents/{id}/subjects | GET | Assigned subjects |
| /api/documents/{id}/subjects/{sid} | POST | Assign subject |
| /api/documents/{id}/subjects/{sid} | DELETE | Unassign subject |
| /api/subjects | GET | List subjects with doc_count |
| /api/subjects | POST | Create subject |
| /api/links | GET, POST | List/create links |
| /api/links/{id} | DELETE | Delete link |
| /api/graph | GET | Link graph data |
| /api/timeline | GET | Documents by date |
| /api/stats | GET | Dashboard statistics |
| /api/collection/process | POST | Full collection processing |
| /api/collection/progress | GET | Processing progress |
| /api/collection/result | GET | Processing result |
| /api/collection/export/text | GET | Export unified text |
| /api/suggestions/topics | POST, GET | AI topic link suggestions |
| /api/suggestions/apply | POST | Apply selected suggestions |
| /api/chat | POST | AI chat |
| /api/corpus/summary | GET | AI corpus summary |
| /api/ml/clusters | GET | ML topic clusters |
| /api/export/documents | GET | Export CSV |
| /api/export/word | GET | Export Word |
| /api/export/excel | GET | Export Excel |
| /api/backup | POST | Create backup |
| /api/backup/list | GET | List backups |
| /api/backup/restore | POST | Restore from backup |
| /api/status | GET | AI status, pdf_folder |
| /api/settings | GET, POST | User settings |
| /api/action-log | GET | Action log |
| /api/health | GET | Health check |
| /api/ai-test | GET | Test AI connection |

### 6.2 Configuration (config.yaml)

| Key | Type | Description |
|-----|------|-------------|
| pdf_folder | string | Path to PDF folder |
| gemini_api_key | string | Gemini API key (from UI or env) |
| http_proxy, https_proxy | string | Proxy URLs (optional) |
| auto_import_on_startup | bool | Auto-import on start |
| auto_ai_analysis | bool | Use AI for analysis |
| host | string | Server host |
| port | int | Server port |

---

## 7. Dependencies

### 7.1 Python Packages

- fastapi, uvicorn
- pdfplumber, PyMuPDF
- pytesseract, Pillow, easyocr
- numpy, scikit-learn
- pydantic, pyyaml, jinja2
- python-docx, openpyxl

### 7.2 External Services (Optional)

- **Gemini API** — AI (key from Google AI Studio / UI settings)

---

## 8. Appendix: Glossary (Arabic)

| عربي | English |
|------|---------|
| مذكرة | Memo |
| اجتماع | Meeting |
| تقرير | Report |
| موضوع | Subject |
| تسلسل | Sequence |
| معالجة المجموعة | Collection processing |

---

*End of Software Requirements Specification*
