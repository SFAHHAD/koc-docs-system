"""
KOC Docs - Fully automatic processing pipeline
Runs on startup: import PDFs -> AI analysis -> auto-link -> auto-subjects
"""
import json
import re
from datetime import datetime
from pathlib import Path
from config import PDF_FOLDER, AUTO_IMPORT_ON_STARTUP, AUTO_AI_ANALYSIS
from database import get_connection, init_db
from logger import log
from pdf_extractor import extract_pdf_content, extract_doc_number, extract_date_from_text, extract_metadata_from_text

def _get_doc(cur, doc_id: int) -> dict:
    cur.execute(
        "SELECT d.id, d.filename, d.subject, c.extracted_text FROM documents d "
        "LEFT JOIN document_content c ON c.document_id = d.id WHERE d.id = ?",
        (doc_id,)
    )
    r = cur.fetchone()
    return dict(r) if r else None

def _update_fts(cur, doc_id: int):
    cur.execute("""
        SELECT id, filename, COALESCE(doc_number,''), COALESCE(subject,''), COALESCE(details,''),
               COALESCE((SELECT extracted_text FROM document_content WHERE document_id = documents.id), '')
        FROM documents WHERE id = ?
    """, (doc_id,))
    r = cur.fetchone()
    cur.execute("DELETE FROM documents_fts WHERE doc_id = ?", (doc_id,))
    cur.execute("""
        INSERT INTO documents_fts(doc_id, filename, doc_number, subject, details, content)
        VALUES(?,?,?,?,?,?)
    """, (r[0], r[1], r[2], r[3], r[4], r[5]))

def run_full_auto(force_reanalyze: bool = False):
    """Run complete automation: import -> AI analysis -> links -> subjects.
    If force_reanalyze=True, re-process ALL existing documents."""
    from ai_service import configure, analyze_document, suggest_related_docs, extract_subjects_from_text
    from config import GEMINI_API_KEY, HTTP_PROXY, HTTPS_PROXY
    from settings_store import get_user_settings
    prefs = get_user_settings()
    init_db()
    gemini_key = (prefs.get("gemini_api_key") or "").strip() or GEMINI_API_KEY or None
    configure(gemini_api_key=gemini_key, gemini_model=prefs.get("gemini_model"), http_proxy=HTTP_PROXY or None, https_proxy=HTTPS_PROXY or None)

    conn = get_connection()
    cur = conn.cursor()

    # 1. Find PDFs (including subfolders)
    pdfs = list(PDF_FOLDER.rglob("*.pdf"))
    imported = 0
    reanalyzed = 0
    for pdf_path in pdfs:
        # Use relative path for subfolders so "folder/file.pdf" is stored
        try:
            rel = pdf_path.relative_to(PDF_FOLDER)
        except ValueError:
            rel = Path(pdf_path.name)
        fn = str(rel).replace("\\", "/")
        existing = cur.execute("SELECT id FROM documents WHERE filename = ?", (fn,)).fetchone()
        if existing and not force_reanalyze:
            continue
        doc_id = existing[0] if existing else None
        doc_num = extract_doc_number(fn)
        content = extract_pdf_content(pdf_path)
        txt = content.get("text", "")

        # 1. Extract FROM FILE content first (subject, date, details)
        subject = content.get("subject", "") or ""
        details = content.get("details", "") or ""
        doc_date = content.get("document_date", "") or extract_date_from_text(txt) or None
        doc_type = "memo"

        # 2. Use AI only to refine or fill gaps when extraction is empty
        if AUTO_AI_ANALYSIS and txt and (not subject or not details):
            try:
                analysis = analyze_document(txt, fn)
                doc_type = analysis.get("doc_type", "memo")
                if not subject:
                    subject = analysis.get("subject", "") or ""
                if not details:
                    details = analysis.get("details", "") or ""
            except Exception as ex:
                log.warning(f"AI analysis failed for {fn}: {ex}")

        if doc_id:
            cur.execute("""
                UPDATE documents SET doc_number=?, doc_type=?, subject=?, details=?, document_date=?
                WHERE id=?
            """, (doc_num, doc_type, subject, details, doc_date or None, doc_id))
            reanalyzed += 1
        else:
            cur.execute("""
                INSERT INTO documents (filename, doc_number, doc_type, subject, details, date_added, document_date)
                VALUES (?, ?, ?, ?, ?, datetime('now'), ?)
            """, (fn, doc_num, doc_type, subject, details, doc_date or None))
            doc_id = cur.lastrowid
            imported += 1

        tables_raw = content.get("tables", [])
        tables_json = json.dumps(tables_raw, ensure_ascii=False, default=str) if tables_raw else None
        cur.execute("""
            INSERT OR REPLACE INTO document_content (document_id, extracted_text, tables_json)
            VALUES (?, ?, ?)
        """, (doc_id, txt or "", tables_json))
        _update_fts(cur, doc_id)
        conn.commit()  # تحرير القفل بعد كل وثيقة لتجنب database is locked

    # 2. AI analysis for docs that have empty subject/details
    if AUTO_AI_ANALYSIS:
        cur.execute("""
            SELECT d.id FROM documents d
            LEFT JOIN document_content c ON c.document_id = d.id
            WHERE (d.subject = '' OR d.details = '') AND c.extracted_text IS NOT NULL AND c.extracted_text != ''
        """)
        to_analyze = [r[0] for r in cur.fetchall()]
        for doc_id in to_analyze[:20]:  # Limit per run
            try:
                cur.execute("SELECT extracted_text FROM document_content WHERE document_id = ?", (doc_id,))
                row = cur.fetchone()
                if not row or not row[0]:
                    continue
                txt = row[0]
                meta = extract_metadata_from_text(txt)
                subj = meta.get("subject", "") or ""
                det = meta.get("details", "") or ""
                dt = meta.get("document_date", "") or None
                doc_type = "memo"
                if not subj or not det:
                    try:
                        analysis = analyze_document(txt)
                        doc_type = analysis.get("doc_type", "memo")
                        if not subj:
                            subj = analysis.get("subject", "") or ""
                        if not det:
                            det = analysis.get("details", "") or ""
                    except Exception as ex:
                        log.warning(f"AI analysis doc {doc_id}: {ex}")
                cur.execute(
                    "UPDATE documents SET doc_type=?, subject=?, details=?, document_date=? WHERE id=?",
                    (doc_type, subj, det, dt, doc_id))
                _update_fts(cur, doc_id)
            except Exception:
                pass
        conn.commit()

    # 3. Auto-link related documents (AI suggests links)
    if AUTO_AI_ANALYSIS:
        cur.execute("SELECT id FROM documents")
        all_ids = [r[0] for r in cur.fetchall()]
        cur.execute("SELECT source_id, target_id FROM document_links")
        existing = {(r[0], r[1]) for r in cur.fetchall()}

        def db_get_doc(oid):
            return _get_doc(cur, oid)

        for doc_id in all_ids[:15]:  # Limit to avoid long run
            cur.execute("SELECT extracted_text FROM document_content WHERE document_id = ?", (doc_id,))
            row = cur.fetchone()
            if not row or not row[0]:
                continue
            try:
                suggestions = suggest_related_docs(doc_id, row[0], all_ids, db_get_doc)
                for target_id, link_type in suggestions:
                    if (doc_id, target_id) not in existing and (target_id, doc_id) not in existing:
                        cur.execute(
                            "INSERT INTO document_links (source_id, target_id, link_type) VALUES (?, ?, ?)",
                            (doc_id, target_id, link_type))
                        existing.add((doc_id, target_id))
            except Exception:
                pass
        conn.commit()

    # 4. Auto-create subjects from document content
    seen_subjects = set()
    cur.execute("SELECT name FROM subjects")
    seen_subjects.update(r[0] for r in cur.fetchall())

    cur.execute("SELECT id, subject, details FROM documents")
    for (doc_id, subj, det) in cur.fetchall():
        text = f"{subj or ''} {det or ''}".strip()
        if not text:
            cur.execute("SELECT extracted_text FROM document_content WHERE document_id = ?", (doc_id,))
            row = cur.fetchone()
            text = (row[0] or "")[:500] if row else ""
        if not text:
            continue
        try:
            topics = extract_subjects_from_text(text)
            if not topics and subj:
                # Split by comma/semicolon if single subject contains multiple
                for part in re.split(r'[،,;]', subj):
                    p = part.strip()[:50]
                    if p:
                        topics.append(p)
            for name in topics:
                name = name.strip()[:80]
                if not name or name in seen_subjects:
                    continue
                cur.execute("INSERT INTO subjects (name) VALUES (?)", (name,))
                sid = cur.lastrowid
                seen_subjects.add(name)
                cur.execute("INSERT OR IGNORE INTO document_subjects VALUES (?, ?)", (doc_id, sid))
        except Exception:
            pass
    conn.commit()

    cur.execute("SELECT COUNT(*) FROM documents")
    total = cur.fetchone()[0]
    try:
        cur.execute(
            "INSERT INTO processing_log (run_at, imported, status) VALUES (?, ?, ?)",
            (datetime.now().isoformat(), imported + reanalyzed, "ok")
        )
        conn.commit()
    except Exception:
        pass
    conn.close()
    log.info(f"Auto-process: imported={imported}, reanalyzed={reanalyzed}, total={total}, pdfs_found={len(pdfs)}")
    return {"imported": imported, "reanalyzed": reanalyzed, "total_pdfs": len(pdfs), "total_documents": total}
