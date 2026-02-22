"""Documents and items API router."""
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Optional, List

from fastapi import APIRouter, HTTPException, Query, UploadFile, File
from fastapi.responses import FileResponse, Response

from database import get_connection
from api_common import (
    resolve_pdf_path,
    expand_search_semantic,
    log_audit,
    update_fts,
    graph_sort_key,
    DELETED_FILTER,
    DocumentUpdate,
    BulkUpdateRequest,
    http_error,
    ErrorCode,
)
from config import PDF_FOLDER
from action_logger import log_action
from pdf_extractor import extract_pdf_content, split_into_correspondences

router = APIRouter(prefix="/documents", tags=["Documents"])


@router.get("")
def list_documents(
    search: Optional[str] = None,
    doc_type: Optional[str] = None,
    subject: Optional[str] = None,
    subject_id: Optional[int] = Query(None),
    date_from: Optional[str] = Query(None),
    date_to: Optional[str] = Query(None),
    sort: Optional[str] = Query("id"),
    limit: int = Query(100, le=500),
    offset: int = 0,
    semantic: bool = Query(False),
    include_deleted: bool = Query(False),
    count_total: bool = Query(False),
):
    conn = get_connection()
    cur = conn.cursor()
    sort_map_doc = {
        "id": "d.id",
        "filename": "d.filename",
        "date": "COALESCE(d.document_date, d.date_added, '') DESC",
        "doc_number": "CAST(d.doc_number AS INTEGER) ASC",
    }
    sort_col = sort_map_doc.get(sort, sort_map_doc["date"])

    if search and search.strip():
        q = expand_search_semantic(search) if semantic else search.strip().replace('"', '""')
        if not q:
            q = " "
        subj_filter = "AND d.id IN (SELECT document_id FROM document_subjects WHERE subject_id = ?)" if subject_id else ""
        date_f = "AND d.document_date >= ?" if date_from else ""
        date_t = "AND d.document_date <= ?" if date_to else ""
        del_f = "" if include_deleted else " " + DELETED_FILTER
        params = [q]
        if subject_id:
            params.append(subject_id)
        if date_from:
            params.append(date_from)
        if date_to:
            params.append(date_to)
        params.extend([limit, offset])
        try:
            cur.execute(f"""
                SELECT d.id, d.filename, d.doc_number, d.doc_type, d.subject, d.details, d.date_added, d.document_date
                FROM documents_fts f JOIN documents d ON d.id = f.doc_id
                WHERE documents_fts MATCH ? {subj_filter} {date_f} {date_t} {del_f}
                ORDER BY {sort_col} LIMIT ? OFFSET ?
            """, params)
        except sqlite3.OperationalError as oe:
            try:
                from logger import log
                log.debug("documents FTS fallback: %s", str(oe)[:80])
            except Exception:
                pass
            subj_cond = "AND id IN (SELECT document_id FROM document_subjects WHERE subject_id = ?)" if subject_id else ""
            date_fb = "AND document_date >= ?" if date_from else ""
            date_tb = "AND document_date <= ?" if date_to else ""
            del_fb = "" if include_deleted else " AND COALESCE(deleted_at,'') = ''"
            fallback_params = [f"%{search}%", f"%{search}%", f"%{search}%"]
            if subject_id:
                fallback_params.append(subject_id)
            if date_from:
                fallback_params.append(date_from)
            if date_to:
                fallback_params.append(date_to)
            fallback_params.extend([limit, offset])
            cur.execute(f"""
                SELECT id, filename, doc_number, doc_type, subject, details, date_added, document_date
                FROM documents WHERE (filename LIKE ? OR subject LIKE ? OR details LIKE ?) {subj_cond} {date_fb} {date_tb} {del_fb}
                ORDER BY id LIMIT ? OFFSET ?
            """, fallback_params)
    else:
        conditions, params = [], []
        if not include_deleted:
            conditions.append("COALESCE(deleted_at,'') = ''")
        if subject_id:
            conditions.append("id IN (SELECT document_id FROM document_subjects WHERE subject_id = ?)")
            params.append(subject_id)
        if doc_type:
            conditions.append("doc_type = ?")
            params.append(doc_type)
        if subject:
            conditions.append("subject LIKE ?")
            params.append(f"%{subject}%")
        if date_from:
            conditions.append("document_date >= ?")
            params.append(date_from)
        if date_to:
            conditions.append("document_date <= ?")
            params.append(date_to)
        where = ("WHERE " + " AND ".join(conditions)) if conditions else ""
        sort_map = {
            "id": "id",
            "filename": "filename",
            "date": "COALESCE(document_date, date_added, '') DESC, doc_number ASC",
            "doc_number": "CAST(doc_number AS INTEGER) ASC, id ASC",
        }
        order_col = sort_map.get(sort, sort_map["date"])
        cur.execute(f"""
            SELECT id, filename, doc_number, doc_type, subject, details, date_added, document_date
            FROM documents {where} ORDER BY {order_col} LIMIT ? OFFSET ?
        """, (*params, limit, offset))

    rows = cur.fetchall()
    total = None
    if count_total:
        conditions, params = [], []
        if not include_deleted:
            conditions.append("COALESCE(deleted_at,'') = ''")
        if subject_id:
            conditions.append("id IN (SELECT document_id FROM document_subjects WHERE subject_id = ?)")
            params.append(subject_id)
        if doc_type:
            conditions.append("doc_type = ?")
            params.append(doc_type)
        if subject:
            conditions.append("subject LIKE ?")
            params.append(f"%{subject}%")
        if date_from:
            conditions.append("document_date >= ?")
            params.append(date_from)
        if date_to:
            conditions.append("document_date <= ?")
            params.append(date_to)
        where = ("WHERE " + " AND ".join(conditions)) if conditions else ""
        cur.execute(f"SELECT COUNT(*) FROM documents {where}", params)
        total = cur.fetchone()[0]
    conn.close()
    log_action("search_documents", details=search or "list_all", entity_type="documents")
    if count_total and total is not None:
        return {"items": [dict(r) for r in rows], "total": total}
    return [dict(r) for r in rows]


@router.post("/upload")
async def upload_document(file: UploadFile = File(...)):
    if not file.filename or not file.filename.lower().endswith(".pdf"):
        http_error(ErrorCode.VALIDATION, "يرجى رفع ملف PDF فقط", 400)
    dest = PDF_FOLDER / file.filename.replace("\\", "/").split("/")[-1]
    try:
        content = await file.read()
        with open(dest, "wb") as f:
            f.write(content)
    except Exception as e:
        http_error(ErrorCode.INTERNAL, str(e)[:150], 500)
    log_action("upload", details=file.filename)
    return {"ok": True, "filename": file.filename, "message": "تم الرفع. شغّل معالجة المجموعة لاستيراده."}


@router.post("/bulk-update")
def bulk_update_documents(data: BulkUpdateRequest):
    if not data.doc_ids:
        http_error(ErrorCode.BAD_REQUEST, "doc_ids مطلوب", 400)
    conn = get_connection()
    cur = conn.cursor()
    updated = 0
    for doc_id in data.doc_ids[:100]:
        updates, params = [], []
        if data.subject is not None:
            updates.append("subject = ?")
            params.append(data.subject)
        if data.doc_type is not None:
            updates.append("doc_type = ?")
            params.append(data.doc_type)
        if updates:
            params.append(doc_id)
            cur.execute(f"UPDATE documents SET {', '.join(updates)} WHERE id = ?", params)
            if cur.rowcount:
                update_fts(cur, doc_id)
                updated += 1
    conn.commit()
    conn.close()
    from simple_cache import invalidate_prefix
    invalidate_prefix("stats")
    invalidate_prefix("timeline")
    return {"ok": True, "updated": updated}


@router.get("/{doc_id}/subjects")
def get_document_subjects(doc_id: int):
    """المواضيع المرتبطة بالوثيقة"""
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("""
        SELECT s.id, s.name FROM subjects s
        JOIN document_subjects ds ON ds.subject_id = s.id
        WHERE ds.document_id = ?
    """, (doc_id,))
    rows = cur.fetchall()
    conn.close()
    return [{"id": r[0], "name": r[1]} for r in rows]


@router.post("/{doc_id}/subjects/{subject_id}")
def assign_subject(doc_id: int, subject_id: int):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("INSERT OR IGNORE INTO document_subjects VALUES (?, ?)", (doc_id, subject_id))
    conn.commit()
    conn.close()
    return {"ok": True}


@router.delete("/{doc_id}/subjects/{subject_id}")
def unassign_subject(doc_id: int, subject_id: int):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("DELETE FROM document_subjects WHERE document_id = ? AND subject_id = ?", (doc_id, subject_id))
    conn.commit()
    conn.close()
    return {"ok": True}


@router.get("/{doc_id}/similar")
def get_similar_documents(doc_id: int):
    """وثائق مشابهة: من الربط + المواضيع + تشابه المحتوى. مُخزَّن في الكاش 60 ثانية."""
    try:
        from simple_cache import get, set
        cached = get(f"similar_{doc_id}")
        if cached is not None:
            return cached
    except Exception:
        pass
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("""
        SELECT d2.id, d2.filename, d2.subject, d2.doc_type
        FROM document_links l
        JOIN documents d2 ON (d2.id = l.target_id AND l.source_id = ?) OR (d2.id = l.source_id AND l.target_id = ?)
        WHERE d2.id != ? AND COALESCE(d2.deleted_at,'') = ''
        LIMIT 10
    """, (doc_id, doc_id, doc_id))
    linked = [dict(r) for r in cur.fetchall()]
    cur.execute("""
        SELECT d.id, d.filename, d.subject, d.doc_type FROM documents d
        JOIN document_subjects ds ON ds.document_id = d.id
        WHERE ds.subject_id IN (SELECT subject_id FROM document_subjects WHERE document_id = ?)
        AND d.id != ? AND COALESCE(d.deleted_at,'') = ''
        LIMIT 10
    """, (doc_id, doc_id))
    same_subject = [dict(r) for r in cur.fetchall()]
    cur.execute("""
        SELECT d.id, d.filename, d.subject, d.doc_type, c.extracted_text, d.details
        FROM documents d LEFT JOIN document_content c ON c.document_id = d.id
        WHERE d.id = ?
    """, (doc_id,))
    doc_row = cur.fetchone()
    cur.execute("""
        SELECT d.id, d.filename, d.subject, d.doc_type, c.extracted_text, d.details
        FROM documents d LEFT JOIN document_content c ON c.document_id = d.id
        WHERE d.id != ? AND COALESCE(d.deleted_at,'') = ''
        ORDER BY d.id LIMIT 200
    """, (doc_id,))
    all_docs = [dict(r) for r in cur.fetchall()]
    conn.close()
    seen = {doc_id}
    result = []
    for d in linked + same_subject:
        if d["id"] not in seen:
            seen.add(d["id"])
            result.append(d)
    if len(result) < 5 and doc_row and all_docs:
        try:
            from ml_service import get_similar_docs_by_content
            doc_text = (doc_row["extracted_text"] or "")[:3000] or (doc_row["details"] or "") or (doc_row["subject"] or "")
            if doc_text.strip():
                similar = get_similar_docs_by_content(doc_text, all_docs, top_k=8)
                for s in similar:
                    if s["doc_id"] not in seen and s["score"] > 0.05:
                        seen.add(s["doc_id"])
                        match = next((x for x in all_docs if x["id"] == s["doc_id"]), None)
                        if match:
                            result.append({"id": match["id"], "filename": match["filename"], "subject": match["subject"], "doc_type": match["doc_type"]})
        except Exception as ex:
            try:
                from logger import log
                log.debug("get_similar ML fallback: %s", str(ex)[:80])
            except Exception:
                pass
    out = result[:10]
    try:
        from simple_cache import set
        set(f"similar_{doc_id}", out, ttl=60)
    except Exception:
        pass
    return out


@router.post("/{doc_id}/rescan")
def rescan_document(doc_id: int):
    """إعادة استخراج وتحليل وثيقة واحدة"""
    import json
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT filename FROM documents WHERE id = ?", (doc_id,))
    row = cur.fetchone()
    if not row:
        conn.close()
        http_error(ErrorCode.NOT_FOUND, "الوثيقة غير موجودة", 404)
    fn = row["filename"].replace("\\", "/")
    pdf_path = resolve_pdf_path(fn)
    if not pdf_path.exists():
        conn.close()
        http_error(ErrorCode.NOT_FOUND, f"ملف PDF غير موجود: {fn}", 404)
    try:
        content = extract_pdf_content(pdf_path)
    except Exception as e:
        conn.close()
        http_error(ErrorCode.INTERNAL, str(e)[:150], 500)
    txt = (content.get("text") or "").strip()
    from config import AUTO_REFINE_TEXT, GEMINI_API_KEY
    from settings_store import get_user_settings
    prefs = get_user_settings()
    from ai_service import configure, refine_extracted_text, analyze_document
    gemini_key = (prefs.get("gemini_api_key") or "").strip() or GEMINI_API_KEY or None
    configure(gemini_api_key=gemini_key, gemini_model=prefs.get("gemini_model"))
    if txt and AUTO_REFINE_TEXT and len(txt) >= 80:
        try:
            refined = refine_extracted_text(txt)
            if refined and len(refined) > 50:
                txt = refined
        except Exception:
            pass
    subject = content.get("subject", "") or ""
    details = content.get("details", "") or ""
    doc_date = content.get("document_date")
    doc_type = "memo"
    if txt and (not subject or not details):
        try:
            analysis = analyze_document(txt, fn)
            doc_type = analysis.get("doc_type", "memo")
            if not subject:
                subject = analysis.get("subject", "") or ""
            if not details:
                details = analysis.get("details", "") or ""
        except Exception as e:
            from logger import log
            log.warning("Rescan AI failed for %s: %s", fn, e)
    tables_raw = content.get("tables", [])
    tables_json = None
    try:
        if tables_raw:
            tables_json = json.dumps(tables_raw, ensure_ascii=False, default=str)
    except (TypeError, ValueError):
        pass
    cur.execute(
        "UPDATE documents SET doc_type=?, subject=?, details=?, document_date=? WHERE id=?",
        (doc_type, subject, details, doc_date or None, doc_id))
    cur.execute(
        "INSERT OR REPLACE INTO document_content (document_id, extracted_text, tables_json) VALUES (?, ?, ?)",
        (doc_id, txt or "", tables_json))
    update_fts(cur, doc_id)
    cur.execute("DELETE FROM document_items WHERE document_id = ?", (doc_id,))
    for idx, item in enumerate(split_into_correspondences(txt) if txt else []):
        cur.execute("""
            INSERT INTO document_items (document_id, item_index, subject, doc_type, document_date, details, extracted_text)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (doc_id, idx, item.get("subject", ""), item.get("doc_type", "memo"), item.get("document_date") or None,
              (item.get("details", "") or "")[:2000], (item.get("extracted_text", "") or "")[:50000]))
        item_id = cur.lastrowid
        subj = item.get("subject", "") or ""
        det = (item.get("details", "") or "")[:2000]
        txt_chunk = (item.get("extracted_text", "") or "")[:10000]
        cur.execute("DELETE FROM document_items_fts WHERE item_id = ?", (item_id,))
        cur.execute("INSERT INTO document_items_fts(item_id, subject, details, content) VALUES (?, ?, ?, ?)",
                    (item_id, subj, det, txt_chunk))
    conn.commit()
    conn.close()
    try:
        from simple_cache import invalidate
        invalidate(f"similar_{doc_id}")
    except Exception:
        pass
    return {"ok": True}


@router.get("/{doc_id}")
def get_document(doc_id: int):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("""
        SELECT d.*, c.extracted_text, c.tables_json
        FROM documents d LEFT JOIN document_content c ON c.document_id = d.id
        WHERE d.id = ?
    """, (doc_id,))
    row = cur.fetchone()
    if not row:
        conn.close()
        http_error(ErrorCode.NOT_FOUND, "الوثيقة غير موجودة", 404)
    doc = dict(row)
    if doc.get("tables_json"):
        import json
        doc["tables"] = json.loads(doc["tables_json"])
    del doc["tables_json"]
    conn.close()
    log_action("view_document", details=doc.get("filename", "")[:100], entity_type="document", entity_id=doc_id)
    return doc


@router.get("/{doc_id}/pdf")
def serve_pdf(doc_id: int):
    try:
        conn = get_connection()
        cur = conn.cursor()
        cur.execute("SELECT filename FROM documents WHERE id = ?", (doc_id,))
        row = cur.fetchone()
        conn.close()
        if not row:
            http_error(ErrorCode.NOT_FOUND, "الوثيقة غير موجودة", 404)
        filename = row[0] if isinstance(row, (tuple, list)) else row["filename"]
        if not filename or not str(filename).strip():
            http_error(ErrorCode.BAD_REQUEST, "اسم الملف مفقود في سجل الوثيقة", 400)
        fn = str(filename).replace("\\", "/").strip()
        pdf_path = resolve_pdf_path(fn)
        if not pdf_path.exists():
            http_error(ErrorCode.NOT_FOUND, f"ملف PDF غير موجود: {pdf_path}", 404)
        if not pdf_path.is_file():
            http_error(ErrorCode.BAD_REQUEST, "المسار ليس ملفاً", 400)
        with open(pdf_path, "rb") as f:
            content = f.read()
        return Response(
            content=content,
            media_type="application/pdf",
            headers={"Content-Disposition": f'inline; filename="{pdf_path.name}"'},
        )
    except HTTPException:
        raise
    except OSError as e:
        http_error(ErrorCode.INTERNAL, f"تعذر فتح/قراءة الملف: {str(e)[:120]}", 500)
    except Exception as e:
        http_error(ErrorCode.INTERNAL, str(e)[:150], 500)


@router.post("/{doc_id}")
def update_document(doc_id: int, data: DocumentUpdate):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT id, subject, doc_type, details FROM documents WHERE id = ?", (doc_id,))
    row = cur.fetchone()
    if not row:
        conn.close()
        http_error(ErrorCode.NOT_FOUND, "الوثيقة غير موجودة", 404)
    old = {"subject": row["subject"], "doc_type": row["doc_type"], "details": row["details"]}
    updates, params = [], []
    for k, v in data.model_dump(exclude_unset=True).items():
        if v is not None:
            updates.append(f"{k} = ?")
            params.append(v)
    if updates:
        params.append(doc_id)
        cur.execute(f"UPDATE documents SET {', '.join(updates)} WHERE id = ?", params)
        update_fts(cur, doc_id)
        new_vals = {k: v for k, v in data.model_dump(exclude_unset=True).items() if v is not None}
        log_audit(cur, "document", doc_id, "update", old, {**old, **new_vals})
    conn.commit()
    conn.close()
    from simple_cache import invalidate_prefix, invalidate
    invalidate_prefix("stats")
    invalidate_prefix("timeline")
    invalidate_prefix("corpus")
    invalidate(f"similar_{doc_id}")
    return {"ok": True}


@router.post("/{doc_id}/soft-delete")
def soft_delete_document(doc_id: int):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("UPDATE documents SET deleted_at = ? WHERE id = ?", (datetime.utcnow().isoformat(), doc_id))
    if cur.rowcount == 0:
        conn.close()
        http_error(ErrorCode.NOT_FOUND, "الوثيقة غير موجودة", 404)
    conn.commit()
    conn.close()
    from simple_cache import invalidate_prefix
    invalidate_prefix("stats")
    invalidate_prefix("timeline")
    return {"ok": True}


@router.post("/{doc_id}/restore")
def restore_document(doc_id: int):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("UPDATE documents SET deleted_at = NULL WHERE id = ?", (doc_id,))
    if cur.rowcount == 0:
        conn.close()
        http_error(ErrorCode.NOT_FOUND, "الوثيقة غير موجودة", 404)
    conn.commit()
    conn.close()
    from simple_cache import invalidate_prefix
    invalidate_prefix("stats")
    invalidate_prefix("timeline")
    return {"ok": True}
