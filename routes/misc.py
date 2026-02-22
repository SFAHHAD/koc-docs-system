"""Misc API routes: graph, import, auto, timeline."""
from typing import Optional

from fastapi import APIRouter, Query
from database import get_connection
from api_common import graph_sort_key, http_error, ErrorCode
from action_logger import log_action

router = APIRouter(tags=["Documents"])


@router.get("/graph")
def get_link_graph(limit: int = Query(200, le=500), full_sequence: bool = Query(False)):
    """Graph data. limit=200 by default to avoid browser slowdown; use ?limit=500 if needed."""
    conn = get_connection()
    cur = conn.cursor()
    try:
        cur.execute("SELECT COUNT(*) FROM document_links")
        total_links = cur.fetchone()[0]
        cur.execute("""
            SELECT l.source_id, l.target_id, l.link_type, l.notes
            FROM document_links l
            LIMIT ?
        """, (limit,))
        links = [{"source_id": r[0], "target_id": r[1], "link_type": r[2] or "sequence", "notes": r[3] or ""} for r in cur.fetchall()]
        truncated = total_links > limit
        doc_ids = set()
        for l in links:
            doc_ids.add(l["source_id"])
            doc_ids.add(l["target_id"])
        _doc_where = "WHERE COALESCE(deleted_at,'') = ''"
        if full_sequence:
            cur.execute(f"""
                SELECT id, filename, subject, doc_type, document_date, doc_number
                FROM documents {_doc_where}
                ORDER BY COALESCE(document_date, '9999-12-31'), COALESCE(CAST(doc_number AS INTEGER), 999999), id
                LIMIT ?
            """, (limit,))
        elif doc_ids:
            placeholders = ",".join("?" * len(doc_ids))
            cur.execute(f"""
                SELECT id, filename, subject, doc_type, document_date, doc_number
                FROM documents WHERE id IN ({placeholders}) AND COALESCE(deleted_at,'') = ''
                ORDER BY COALESCE(document_date, '9999-12-31'), COALESCE(CAST(doc_number AS INTEGER), 999999), id
            """, list(doc_ids))
        else:
            cur.execute(f"""
                SELECT id, filename, subject, doc_type, document_date, doc_number
                FROM documents {_doc_where}
                ORDER BY COALESCE(document_date, '9999-12-31'), id
                LIMIT 50
            """)
        raw = [dict(r) for r in cur.fetchall()]
        raw.sort(key=graph_sort_key)
        nodes = [{"id": r["id"], "filename": r["filename"], "subject": r["subject"] or "", "doc_type": r["doc_type"] or "memo",
                 "document_date": (r["document_date"] if "document_date" in r.keys() else "") or "",
                 "doc_number": (r["doc_number"] if "doc_number" in r.keys() else "") or ""} for r in raw]
    except Exception as e:
        conn.close()
        http_error(ErrorCode.INTERNAL, str(e)[:150], 500)
    conn.close()
    return {"nodes": nodes, "links": links, "total_links": total_links, "truncated": truncated}


@router.post("/import")
def import_pdfs(force: bool = Query(False)):
    """Import PDFs. Use ?force=true to re-analyze ALL existing documents."""
    try:
        from auto_processor import run_full_auto
        return run_full_auto(force_reanalyze=force)
    except Exception as e:
        from logger import log
        log.exception("Import failed")
        msg = str(e)[:200]
        hint = "تحقق من: مجلد PDF في config.yaml، مفتاح Gemini من الإعدادات، واتصال الإنترنت أو البروكسي."
        if "Gemini" in msg or "429" in msg or "API" in msg:
            hint = "فشل الاتصال بـ Gemini. تحقق من المفتاح والإنترنت أو جرّب بعد دقائق (حد المعدل)."
        if "PDF" in msg or "path" in msg.lower() or "folder" in msg.lower():
            hint = "تحقق من مسار مجلد PDF في config.yaml (pdf_folder)."
        http_error(ErrorCode.INTERNAL, f"{msg} — {hint}", 500)


@router.post("/auto")
def run_auto():
    """Trigger full automatic processing"""
    try:
        from auto_processor import run_full_auto
        return run_full_auto()
    except Exception as e:
        http_error(ErrorCode.INTERNAL, str(e)[:150], 500)


@router.get("/timeline")
def get_timeline(limit: int = Query(50, le=100)):
    """Documents in chronological order. Cached for performance."""
    from simple_cache import get, set
    cache_key = f"timeline_{limit}"
    cached = get(cache_key)
    if cached is not None:
        return cached
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("""
        SELECT id, filename, doc_number, doc_type, subject, date_added, document_date
        FROM documents WHERE COALESCE(deleted_at,'') = ''
        ORDER BY COALESCE(document_date, date_added) DESC LIMIT ?
    """, (limit,))
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()
    set(cache_key, rows, ttl=30)
    return rows
