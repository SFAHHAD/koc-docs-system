"""ML API: clusters, corpus summary."""
from fastapi import APIRouter, Query

from database import get_connection

router = APIRouter(tags=["AI"])


@router.get("/ml/clusters")
def get_ml_clusters(n_clusters: int = Query(8, ge=3, le=15), max_docs: int = Query(500, ge=50, le=1000)):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("""
        SELECT d.id, d.filename, d.subject, d.details, c.extracted_text
        FROM documents d
        LEFT JOIN document_content c ON c.document_id = d.id
        WHERE COALESCE(d.deleted_at,'') = ''
        LIMIT ?
    """, (max_docs,))
    docs = [{"id": r[0], "filename": r[1], "subject": r[2] or "", "details": r[3] or "", "extracted_text": r[4] or ""} for r in cur.fetchall()]
    conn.close()
    if not docs:
        return {"clusters": []}
    from ml_service import cluster_documents_by_topic
    clusters = cluster_documents_by_topic(docs, n_clusters=n_clusters)
    return {"clusters": clusters}


@router.get("/corpus/summary")  # /api/corpus/summary
def get_corpus_summary():
    from simple_cache import get, set
    cached = get("corpus_summary")
    if cached is not None:
        return cached
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("""
        SELECT c.extracted_text FROM document_content c
        JOIN documents d ON d.id = c.document_id
        WHERE c.extracted_text IS NOT NULL AND c.extracted_text != ''
        AND COALESCE(d.deleted_at,'') = '' LIMIT 30
    """)
    texts = [r[0] for r in cur.fetchall() if r[0]]
    conn.close()
    if not texts:
        return {"summary": "لا يوجد محتوى. قم بمعالجة المجموعة أولاً."}
    from ai_service import configure, summarize_corpus
    from config import GEMINI_API_KEY
    from settings_store import get_user_settings
    prefs = get_user_settings()
    gemini_key = (prefs.get("gemini_api_key") or "").strip() or GEMINI_API_KEY or None
    configure(gemini_api_key=gemini_key, gemini_model=prefs.get("gemini_model"))
    summary = summarize_corpus(texts)
    out = {"summary": summary or "تعذر إنشاء الملخص."}
    set("corpus_summary", out, ttl=300)
    return out
