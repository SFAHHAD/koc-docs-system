"""Shared dependencies, models, and helpers for KOC API."""
import sqlite3
from pathlib import Path
from typing import Optional, List
from pydantic import BaseModel
from fastapi import HTTPException

from config import PDF_FOLDER, DB_PATH
from database import get_connection


# --- Unified error codes and messages ---
class ErrorCode:
    NOT_FOUND = "NOT_FOUND"
    BAD_REQUEST = "BAD_REQUEST"
    INTERNAL = "INTERNAL_ERROR"
    VALIDATION = "VALIDATION_ERROR"
    UNAUTHORIZED = "UNAUTHORIZED"
    SERVICE_UNAVAILABLE = "SERVICE_UNAVAILABLE"


_ERROR_MSGS = {
    ErrorCode.NOT_FOUND: "العنصر غير موجود",
    ErrorCode.BAD_REQUEST: "طلب غير صالح",
    ErrorCode.INTERNAL: "خطأ داخلي. راجع السجلات.",
    ErrorCode.VALIDATION: "بيانات غير صالحة",
    ErrorCode.UNAUTHORIZED: "غير مصرح",
    ErrorCode.SERVICE_UNAVAILABLE: "الخدمة غير جاهزة",
}


def http_error(code: str, detail: Optional[str] = None, status_code: int = 400) -> HTTPException:
    """Raise HTTPException with unified format: {code, message, detail}."""
    msg = _ERROR_MSGS.get(code, str(code))
    body = {"code": code, "message": msg}
    if detail:
        body["detail"] = detail[:200]
    raise HTTPException(status_code=status_code, detail=body)


def resolve_pdf_path(filename: str) -> Path:
    """إيجاد مسار ملف PDF — يحاول مسارات بديلة عند نقل المجلد. يمنع path traversal."""
    fn = (filename or "").replace("\\", "/").strip()
    if ".." in fn or fn.startswith("/"):
        fn = fn.split("/")[-1] if "/" in fn else fn
    fn = fn.lstrip("/")
    pdf_root = PDF_FOLDER.resolve()
    # If filename looks like an absolute path, use it only if under pdf_root
    try:
        p_abs = Path(fn)
        if p_abs.is_absolute() and p_abs.exists():
            if str(p_abs.resolve()).startswith(str(pdf_root)):
                return p_abs.resolve()
            fn = p_abs.name
    except (OSError, RuntimeError):
        pass
    p = (PDF_FOLDER / fn).resolve()
    if not str(p).startswith(str(pdf_root)):
        p = pdf_root / fn
    if p.exists():
        return p
    alt = pdf_root / "documents" / fn if "/" not in fn else Path()
    return alt if alt.exists() else p


def expand_search_semantic(query: str) -> str:
    """بحث دلالي: تحويل كلمات البحث إلى OR."""
    q = (query or "").strip()
    if not q or " OR " in q or " AND " in q or '"' in q:
        return q
    words = [w.strip() for w in q.split() if len(w.strip()) > 1]
    if len(words) < 2:
        return q
    return " OR ".join(f'"{w}"' for w in words[:5])


def log_audit(cur, entity_type: str, entity_id: int, action: str, old_vals: dict = None, new_vals: dict = None):
    try:
        import json
        cur.execute("""
            INSERT INTO audit_log (entity_type, entity_id, action, old_values, new_values)
            VALUES (?, ?, ?, ?, ?)
        """, (entity_type, entity_id, action,
              json.dumps(old_vals, ensure_ascii=False) if old_vals else None,
              json.dumps(new_vals, ensure_ascii=False) if new_vals else None))
    except Exception as e:
        try:
            from logger import log
            log.debug("Audit log write failed: %s", str(e)[:80])
        except Exception:
            pass


def update_fts(cur, doc_id: int):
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


def graph_sort_key(n):
    try:
        num = "".join(filter(str.isdigit, str(n.get("doc_number") or "")))[:8]
        num_val = int(num) if num else 999999
    except (ValueError, TypeError):
        num_val = 999999
    return (n.get("document_date") or "9999-12-31", num_val, n["id"])


DELETED_FILTER = "AND COALESCE(d.deleted_at,'') = ''"


# Pydantic models
class DocumentCreate(BaseModel):
    filename: str
    doc_number: Optional[str] = None
    doc_type: Optional[str] = None
    subject: Optional[str] = None
    details: Optional[str] = None


class DocumentUpdate(BaseModel):
    doc_number: Optional[str] = None
    doc_type: Optional[str] = None
    subject: Optional[str] = None
    details: Optional[str] = None


class LinkCreate(BaseModel):
    source_id: int
    target_id: int
    link_type: str = "references"
    notes: Optional[str] = None


class SubjectCreate(BaseModel):
    name: str
    parent_id: Optional[int] = None


class ApplySuggestionsRequest(BaseModel):
    suggestions: List[dict]


class BulkUpdateRequest(BaseModel):
    doc_ids: List[int]
    subject: Optional[str] = None
    doc_type: Optional[str] = None


class ChatRequest(BaseModel):
    query: str
