"""Items (correspondences) API router."""
import sqlite3
from typing import Optional

from fastapi import APIRouter, HTTPException, Query

from database import get_connection
from api_common import expand_search_semantic, http_error, ErrorCode
from action_logger import log_action

router = APIRouter(prefix="/items", tags=["Documents"])


@router.get("")
def list_items(
    search: Optional[str] = None,
    doc_type: Optional[str] = None,
    subject: Optional[str] = None,
    subject_id: Optional[int] = Query(None),
    date_from: Optional[str] = Query(None),
    date_to: Optional[str] = Query(None),
    sort: Optional[str] = Query("date"),
    limit: int = Query(200, le=500),
    offset: int = 0,
    semantic: bool = Query(False),
):
    try:
        conn = get_connection()
        cur = conn.cursor()
        sort_map = {
            "date": "COALESCE(i.document_date, d.document_date, '') DESC, d.id ASC, i.item_index ASC",
            "id": "i.id",
            "subject": "i.subject",
            "filename": "d.filename ASC, i.item_index ASC",
            "doc_number": "COALESCE(CAST(d.doc_number AS INTEGER), 999999) ASC, i.item_index ASC",
        }
        order = sort_map.get(sort, sort_map["date"])
        if search and search.strip():
            q = expand_search_semantic(search) if semantic else search.strip().replace('"', '""')
            extra_conditions = ["COALESCE(d.deleted_at,'') = ''"]
            extra_params = []
            if date_from:
                extra_conditions.append("COALESCE(i.document_date, d.document_date, '') >= ?")
                extra_params.append(date_from)
            if date_to:
                extra_conditions.append("COALESCE(i.document_date, d.document_date, '') <= ?")
                extra_params.append(date_to)
            extra_sql = " AND " + " AND ".join(extra_conditions)
            try:
                cur.execute(f"""
                    SELECT i.id, i.document_id, i.subject, i.doc_type, i.document_date, i.details, i.extracted_text,
                           d.filename, d.doc_number
                    FROM document_items_fts f JOIN document_items i ON i.id = f.item_id
                    JOIN documents d ON d.id = i.document_id
                    WHERE document_items_fts MATCH ? {extra_sql}
                    ORDER BY {order} LIMIT ? OFFSET ?
                """, (q, *extra_params, limit, offset))
            except sqlite3.OperationalError:
                base_cond = "i.subject LIKE ? OR i.details LIKE ? OR i.extracted_text LIKE ?"
                cur.execute(f"""
                    SELECT i.id, i.document_id, i.subject, i.doc_type, i.document_date, i.details, i.extracted_text,
                           d.filename, d.doc_number
                    FROM document_items i JOIN documents d ON d.id = i.document_id
                    WHERE ({base_cond}) {extra_sql}
                    ORDER BY {order} LIMIT ? OFFSET ?
                """, (f"%{search}%", f"%{search}%", f"%{search}%", *extra_params, limit, offset))
        else:
            conditions, params = ["COALESCE(d.deleted_at,'') = ''"], []
            if subject_id:
                conditions.append("d.id IN (SELECT document_id FROM document_subjects WHERE subject_id = ?)")
                params.append(subject_id)
            if doc_type:
                conditions.append("i.doc_type = ?")
                params.append(doc_type)
            if subject:
                conditions.append("i.subject LIKE ?")
                params.append(f"%{subject}%")
            if date_from:
                conditions.append("COALESCE(i.document_date, d.document_date, '') >= ?")
                params.append(date_from)
            if date_to:
                conditions.append("COALESCE(i.document_date, d.document_date, '') <= ?")
                params.append(date_to)
            where = " AND ".join(conditions)
            cur.execute(f"""
                SELECT i.id, i.document_id, i.subject, i.doc_type, i.document_date, i.details, i.extracted_text,
                       d.filename, d.doc_number
                FROM document_items i JOIN documents d ON d.id = i.document_id
                WHERE {where} ORDER BY {order} LIMIT ? OFFSET ?
            """, (*params, limit, offset))
        rows = cur.fetchall()
        conn.close()
        log_action("search_items", details=search or "list_all", entity_type="items")
        return [dict(r) for r in rows]
    except Exception as ex:
        try:
            from logger import log
            log.warning("list_items fallback: %s", str(ex)[:200])
        except Exception:
            pass
        conn = get_connection()
        cur = conn.cursor()
        conditions, params = ["COALESCE(deleted_at,'') = ''"], []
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
            conditions.append("COALESCE(document_date, '') >= ?")
            params.append(date_from)
        if date_to:
            conditions.append("COALESCE(document_date, '') <= ?")
            params.append(date_to)
        where = " WHERE " + " AND ".join(conditions)
        cur.execute(f"SELECT id, filename, doc_number, doc_type, subject, details, date_added, document_date FROM documents {where} ORDER BY id LIMIT ?", (*params, limit))
        rows = cur.fetchall()
        conn.close()
        return [{"id": r[0], "document_id": r[0], "subject": r[4], "doc_type": r[3], "document_date": r[7], "details": r[5] or "", "filename": r[1], "doc_number": r[2], "_isDoc": True} for r in rows]


@router.get("/{item_id}")
def get_item(item_id: int):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("""
        SELECT i.*, d.filename, d.doc_number, d.subject as doc_subject
        FROM document_items i JOIN documents d ON d.id = i.document_id WHERE i.id = ?
    """, (item_id,))
    row = cur.fetchone()
    if not row:
        cur.execute("SELECT id, filename, doc_number, doc_type, subject, details, document_date FROM documents WHERE id = ?", (item_id,))
        doc_row = cur.fetchone()
        conn.close()
        if doc_row:
            return {"id": doc_row[0], "document_id": doc_row[0], "subject": doc_row[4] or "", "doc_type": doc_row[3] or "memo", "document_date": doc_row[6], "details": doc_row[5] or "", "filename": doc_row[1], "extracted_text": None}
        http_error(ErrorCode.NOT_FOUND, "المراسلة غير موجودة", 404)
    conn.close()
    log_action("view_item", details=(row["subject"] or "")[:100], entity_type="item", entity_id=item_id)
    return dict(row)
