"""AI Chat API router."""
import sqlite3

from fastapi import APIRouter, HTTPException

from database import get_connection
from api_common import ChatRequest, http_error, ErrorCode
from action_logger import log_action

router = APIRouter(prefix="/chat", tags=["AI"])


@router.post("")
def chat_with_documents(req: ChatRequest):
    query = (req.query or "").strip()
    if not query:
        http_error(ErrorCode.VALIDATION, "أدخل سؤالاً", 400)
    conn = get_connection()
    cur = conn.cursor()
    context = []
    q_esc = query.replace('"', '""')[:100]
    try:
        if q_esc:
            cur.execute("SELECT d.filename, i.subject, i.extracted_text FROM document_items_fts f JOIN document_items i ON i.id = f.item_id JOIN documents d ON d.id = i.document_id WHERE document_items_fts MATCH ? AND i.extracted_text IS NOT NULL AND i.extracted_text != '' AND COALESCE(d.deleted_at,'') = '' LIMIT 20", (q_esc,))
            rows = cur.fetchall()
            context = [(f"{r[0]} - {r[1] or ''}", (r[2] or "")[:1500]) for r in rows]
    except sqlite3.OperationalError:
        pass
    if not context:
        try:
            cur.execute("SELECT d.filename, i.subject, i.extracted_text FROM document_items i JOIN documents d ON d.id = i.document_id WHERE i.extracted_text IS NOT NULL AND i.extracted_text != '' AND COALESCE(d.deleted_at,'') = '' LIMIT 15")
            for r in cur.fetchall():
                context.append((f"{r[0]} - {r[1] or ''}", (r[2] or "")[:1200]))
        except sqlite3.OperationalError:
            pass
    if not context:
        cur.execute("SELECT d.filename, d.subject, c.extracted_text FROM documents d LEFT JOIN document_content c ON c.document_id = d.id WHERE c.extracted_text IS NOT NULL AND c.extracted_text != '' AND COALESCE(d.deleted_at,'') = '' LIMIT 15")
        for r in cur.fetchall():
            context.append((f"{r[0]} - {r[1] or ''}", (r[2] or "")[:1200]))
    cur.execute("SELECT COUNT(*) FROM documents WHERE COALESCE(deleted_at,'') = ''")
    doc_count = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM document_items WHERE extracted_text IS NOT NULL AND extracted_text != ''")
    with_text_count = cur.fetchone()[0]
    if with_text_count == 0:
        cur.execute("SELECT COUNT(*) FROM document_content WHERE extracted_text IS NOT NULL AND extracted_text != ''")
        with_text_count = cur.fetchone()[0]
    conn.close()
    from ai_service import configure, chat_with_corpus
    from config import GEMINI_API_KEY, HTTP_PROXY, HTTPS_PROXY
    from settings_store import get_user_settings
    prefs = get_user_settings()
    gemini_key = (prefs.get("gemini_api_key") or "").strip() or GEMINI_API_KEY or None
    configure(gemini_api_key=gemini_key, gemini_model=prefs.get("gemini_model"), http_proxy=HTTP_PROXY or None, https_proxy=HTTPS_PROXY or None)
    answer = chat_with_corpus(query, context, doc_count=doc_count, with_text_count=with_text_count)
    log_action("chat", details=query[:100] if query else "")
    return {"answer": answer, "sources_count": len(context)}
