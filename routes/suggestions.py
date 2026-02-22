"""AI topic suggestions API router."""
from fastapi import APIRouter, HTTPException

from database import get_connection
from api_common import ApplySuggestionsRequest, http_error, ErrorCode
from action_logger import log_action

router = APIRouter(prefix="/suggestions", tags=["AI"])


@router.post("/topics")
@router.get("/topics")
def get_topic_suggestions():
    """اقتراحات ربط وثائق متشابهة بالموضوع باستخدام الذكاء الاصطناعي."""
    try:
        from ai_service import configure, suggest_topic_links
        from config import GEMINI_API_KEY, HTTP_PROXY, HTTPS_PROXY
        from settings_store import get_user_settings
        prefs = get_user_settings()
        gemini_key = (prefs.get("gemini_api_key") or "").strip() or GEMINI_API_KEY or None
        configure(gemini_api_key=gemini_key, gemini_model=prefs.get("gemini_model"), http_proxy=HTTP_PROXY or None, https_proxy=HTTPS_PROXY or None)
    except Exception as e:
        http_error(ErrorCode.INTERNAL, f"خطأ في تكوين AI: {str(e)[:100]}", 500)
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("""
        SELECT d.id, d.filename, d.subject, d.details,
               COALESCE(c.extracted_text, '') as extracted_text
        FROM documents d
        LEFT JOIN document_content c ON c.document_id = d.id
        WHERE COALESCE(d.deleted_at, '') = ''
        ORDER BY d.id LIMIT 50
    """)
    rows = cur.fetchall()
    cur.execute("SELECT source_id, target_id FROM document_links WHERE link_type = 'topic'")
    existing = {(r[0], r[1]) for r in cur.fetchall()}
    conn.close()
    docs = []
    for r in rows:
        rd = dict(r)
        docs.append({
            "id": rd["id"],
            "subject": rd.get("subject") or "",
            "filename": rd.get("filename") or "",
            "details": rd.get("details") or "",
            "text_snippet": (rd.get("extracted_text") or "")[:800] or (rd.get("details") or "")
        })
    # عدد الوثائق ذات محتوى كافٍ
    docs_with_content = sum(1 for d in docs if len((d.get("text_snippet") or d.get("subject") or "").strip()) >= 10)
    if len(docs) < 2:
        return {"suggestions": [], "error": None, "hint": "يحتاج نظام الاقتراحات إلى وثائقين على الأقل."}
    if docs_with_content < 2:
        return {"suggestions": [], "error": None, "hint": "لم يُستخرج نص من الوثائق. قم بمعالجة المجموعة أولاً وتأكد من إعداد OCR (EasyOCR أو Tesseract) في config.yaml."}
    try:
        suggestions, ai_error = suggest_topic_links(docs)
    except Exception as e:
        return {"suggestions": [], "error": str(e)[:200], "hint": None}
    if ai_error:
        return {"suggestions": [], "error": ai_error[:250], "hint": "أضف مفتاح Gemini من الإعدادات (إجراءات → إعدادات)"}
    result = []
    for s in suggestions:
        a, b = s["source_id"], s["target_id"]
        if (a, b) not in existing and (b, a) not in existing:
            info_a = next((d for d in docs if d["id"] == a), {})
            info_b = next((d for d in docs if d["id"] == b), {})
            s["source_subject"] = info_a.get("subject", "")[:80]
            s["target_subject"] = info_b.get("subject", "")[:80]
            result.append(s)
            existing.add((a, b))
    if not result and len(docs) >= 2:
        try:
            from ml_service import get_similar_docs_by_content
            docs_ml = [{"id": x["id"], "subject": x.get("subject", ""), "details": "", "extracted_text": x.get("text_snippet", "")} for x in docs]
            seen_pairs = set()
            for d in docs:
                txt = (d.get("text_snippet") or d.get("subject") or "")[:1000]
                if not txt:
                    continue
                others = [x for x in docs_ml if x["id"] != d["id"]]
                similars = get_similar_docs_by_content(txt, others, top_k=3)
                for s in similars:
                    a, b = d["id"], s["doc_id"]
                    key = (min(a, b), max(a, b))
                    if key in existing or key in seen_pairs:
                        continue
                    seen_pairs.add(key)
                    info_b = next((x for x in docs if x["id"] == b), {})
                    info_a = next((x for x in docs if x["id"] == key[0]), {})
                    result.append({
                        "source_id": key[0], "target_id": key[1],
                        "reason": "تشابه محتوى (تعلم آلي)",
                        "source_subject": (info_a.get("subject") or "")[:80],
                        "target_subject": (info_b.get("subject") or "")[:80]
                    })
                    if len(result) >= 10:
                        break
                if len(result) >= 10:
                    break
        except Exception:
            pass
    # تراجع: اقتراحات من تشابه الموضوع أو اسم الملف (عند غياب المحتوى المستخرج)
    if not result and len(docs) >= 2:
        import re
        def _words(s):
            return set(re.findall(r'[\u0600-\u06FF\u0750-\u077F]+|[a-zA-Z]+|\d+', (s or "")))
        seen_keys = {(min(a, b), max(a, b)) for a, b in existing}
        for i, da in enumerate(docs):
            wa = _words((da.get("subject") or "") + " " + (da.get("filename", "").replace(".pdf", "")))
            if len(wa) < 2:
                continue
            for j, db in enumerate(docs):
                if i >= j or da["id"] == db["id"]:
                    continue
                wb = _words((db.get("subject") or "") + " " + (db.get("filename", "").replace(".pdf", "")))
                overlap = len(wa & wb)
                if overlap >= 2 or (overlap >= 1 and len(wa) <= 4):
                    key = (min(da["id"], db["id"]), max(da["id"], db["id"]))
                    if key in seen_keys:
                        continue
                    seen_keys.add(key)
                    result.append({
                        "source_id": key[0], "target_id": key[1],
                        "reason": "تشابه في الموضوع/اسم الملف",
                        "source_subject": (da.get("subject") or da.get("filename", ""))[:80],
                        "target_subject": (db.get("subject") or db.get("filename", ""))[:80]
                    })
                    if len(result) >= 8:
                        break
            if len(result) >= 8:
                break
    if not result and len(docs) >= 2:
        hint = "لم يُعثر على اقتراحات. جرّب: 1) معالجة المجموعة 2) التأكد من استخراج النص (config: scanned_only، ocr_prefer)"
    else:
        hint = None
    return {"suggestions": result, "error": None, "hint": hint}


@router.post("/apply")
def apply_suggestions(req: ApplySuggestionsRequest):
    applied = 0
    conn = get_connection()
    cur = conn.cursor()
    for s in req.suggestions or []:
        src = int(s.get("source_id", 0))
        tgt = int(s.get("target_id", 0))
        if src and tgt and src != tgt:
            cur.execute("""
                INSERT OR IGNORE INTO document_links (source_id, target_id, link_type, notes)
                VALUES (?, ?, 'topic', ?)
            """, (min(src, tgt), max(src, tgt), s.get("reason", "")[:100]))
            if cur.rowcount:
                applied += 1
    conn.commit()
    conn.close()
    log_action("apply_suggestions", details=f"applied {applied} topic links", entity_type="suggestions")
    return {"ok": True, "applied": applied}
