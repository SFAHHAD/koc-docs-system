"""Admin API."""
import time, shutil
from datetime import datetime
from fastapi import APIRouter, HTTPException, Query, Request, Depends
from pydantic import BaseModel
from api_common import http_error, ErrorCode
from database import get_connection
from config import PDF_FOLDER, DB_PATH, DATA_DIR
from action_logger import log_action
from routes.auth import get_user_by_token

router = APIRouter(tags=["Health"])


def require_admin(request: Request) -> dict:
    """Require current user to be admin. Use as Depends(require_admin)."""
    user = getattr(request.state, "user", None)
    if not user or not user.get("is_admin"):
        raise HTTPException(status_code=403, detail="المسموح للمسؤول فقط")
    return user


@router.get("/health/ready")
def health_ready():
    """Lightweight liveness/readiness (DB + PDF only, ~1ms)."""
    try:
        conn = get_connection()
        cur = conn.cursor()
        cur.execute("SELECT 1")
        cur.fetchone()
        conn.close()
        pdf_ok = PDF_FOLDER.exists() and PDF_FOLDER.is_dir()
        return {"ok": pdf_ok, "ready": pdf_ok}
    except Exception:
        http_error(ErrorCode.SERVICE_UNAVAILABLE, "الخدمة غير جاهزة", 503)


@router.get("/health")
def health(check_ai: bool = Query(False, description="Include AI connectivity check (slower)")):
    """Health check. Set check_ai=true to verify AI (adds ~2-4s)."""
    t0 = time.perf_counter()
    db_ok = pdf_ok = False
    ai_ok = None
    try:
        conn = get_connection()
        cur = conn.cursor()
        cur.execute("SELECT 1")
        cur.fetchone()
        conn.close()
        db_ok = True
    except Exception:
        pass
    try:
        pdf_ok = PDF_FOLDER.exists() and PDF_FOLDER.is_dir()
    except Exception:
        pass
    if check_ai:
        try:
            from ai_service import configure, is_ai_available
            from config import GEMINI_API_KEY, HTTP_PROXY, HTTPS_PROXY
            from settings_store import get_user_settings
            prefs = get_user_settings()
            gemini_key = (prefs.get("gemini_api_key") or "").strip() or GEMINI_API_KEY or None
            configure(gemini_api_key=gemini_key, gemini_model=prefs.get("gemini_model"), http_proxy=HTTP_PROXY or None, https_proxy=HTTPS_PROXY or None)
            ai_ok = is_ai_available()
        except Exception:
            ai_ok = False
    elapsed_ms = round((time.perf_counter() - t0) * 1000)
    return {"ok": db_ok and pdf_ok, "version": "1.0", "database": "ok" if db_ok else "error", "pdf_folder": "ok" if pdf_ok else "missing_or_invalid", "ai_available": ai_ok, "response_time_ms": elapsed_ms}

@router.get("/ai-test")
def ai_test(provider: str = Query(None, description="اختبار الاتصال بـ Gemini")):
    """Test Gemini connection."""
    try:
        from ai_service import configure, test_connection, test_provider
        from config import GEMINI_API_KEY, HTTP_PROXY, HTTPS_PROXY
        from settings_store import get_user_settings
        prefs = get_user_settings()
        gemini_key = (prefs.get("gemini_api_key") or "").strip() or GEMINI_API_KEY or None
        configure(gemini_api_key=gemini_key, gemini_model=prefs.get("gemini_model"), http_proxy=HTTP_PROXY or None, https_proxy=HTTPS_PROXY or None)
        if provider and provider != "auto":
            if provider == "all":
                results = [test_provider("gemini")]
                return {"providers": results}
            r = test_provider(provider.strip().lower())
            return {"ok": r["ok"], "provider": r["provider"], "message": r.get("message"), "error": r.get("error")}
        ok, err = test_connection()
        return {"ok": ok, "message": "OK"} if ok else {"ok": False, "error": err or "Unknown"}
    except Exception as e:
        return {"ok": False, "error": str(e)[:300]}

@router.get("/action-log")
def get_action_log(limit: int = Query(100, le=500), _: dict = Depends(require_admin)):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT action, details, entity_type, entity_id, created_at FROM action_log ORDER BY id DESC LIMIT ?", (limit,))
    rows = cur.fetchall()
    conn.close()
    return [dict(r) for r in rows]

@router.get("/settings")
def get_settings():
    from settings_store import get_user_settings
    return get_user_settings()

@router.post("/settings")
async def update_settings(req: Request):
    from settings_store import save_user_settings, get_user_settings, _normalize_model
    try:
        body = await req.json()
    except Exception:
        body = {}
    current = get_user_settings()
    updates = {}
    if "gemini_api_key" in body:
        key_val = str(body["gemini_api_key"] or "").strip()
        if key_val:
            updates["gemini_api_key"] = key_val
    # Always persist gemini_model so the file always has it. Prefer body, then query, then current.
    model_val = body.get("gemini_model") or body.get("model") or req.query_params.get("gemini_model")
    if model_val is not None and str(model_val).strip() != "":
        updates["gemini_model"] = _normalize_model(model_val)
    else:
        updates["gemini_model"] = _normalize_model(current.get("gemini_model"))
    if not updates:
        return {"ok": True, "settings": get_user_settings()}
    try:
        return {"ok": True, "settings": save_user_settings(updates)}
    except Exception as e:
        http_error(ErrorCode.INTERNAL, str(e)[:200], 500)

@router.get("/status")
def get_status():
    ai_ok, ai_hint = False, ""
    try:
        from ai_service import configure, is_ai_available
        from config import GEMINI_API_KEY, HTTP_PROXY, HTTPS_PROXY
        from settings_store import get_user_settings
        prefs = get_user_settings()
        gemini_key = (prefs.get("gemini_api_key") or "").strip() or GEMINI_API_KEY or None
        configure(gemini_api_key=gemini_key, gemini_model=prefs.get("gemini_model"), http_proxy=HTTP_PROXY or None, https_proxy=HTTPS_PROXY or None)
        ai_ok = is_ai_available()
        if not ai_ok:
            ai_hint = "أضف مفتاح Gemini من الإعدادات (aistudio.google.com)"
    except Exception as e:
        ai_hint = str(e)[:100]
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) FROM documents WHERE COALESCE(deleted_at,'') = ''")
    doc_count = cur.fetchone()[0]
    cur.execute("SELECT run_at, imported, links_created, status FROM processing_log ORDER BY id DESC LIMIT 1")
    last_run = cur.fetchone()
    conn.close()
    return {"ai_available": ai_ok, "documents": doc_count, "ai_hint": ai_hint, "last_processed": dict(last_run) if last_run else None, "pdf_folder": str(PDF_FOLDER.resolve())}

@router.get("/stats")
def get_stats():
    from simple_cache import get, set
    cached = get("stats")
    if cached is not None:
        return cached
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) FROM documents WHERE COALESCE(deleted_at,'') = ''")
    total = cur.fetchone()[0]
    cur.execute("SELECT doc_type, COUNT(*) FROM documents WHERE COALESCE(deleted_at,'') = '' GROUP BY doc_type")
    by_type = {r[0] or "memo": r[1] for r in cur.fetchall()}
    cur.execute("SELECT COUNT(*) FROM document_items")
    total_items = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM document_links")
    links_count = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM document_links WHERE link_type = 'topic'")
    topic_links_count = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM subjects")
    subjects_count = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM document_content WHERE extracted_text IS NOT NULL AND extracted_text != ''")
    with_text_count = cur.fetchone()[0]
    cur.execute("SELECT id, filename, doc_number, doc_type, subject, date_added, document_date FROM documents WHERE COALESCE(deleted_at,'') = '' ORDER BY COALESCE(document_date, date_added) DESC, id DESC LIMIT 10")
    recent = [dict(r) for r in cur.fetchall()]
    conn.close()
    out = {"total_documents": total, "total_items": total_items, "by_type": by_type, "links_count": links_count, "topic_links_count": topic_links_count, "subjects_count": subjects_count, "with_text_count": with_text_count, "recent": recent}
    set("stats", out, ttl=60)
    return out

@router.post("/clear-extraction")
def clear_extraction_from_db(_: dict = Depends(require_admin)):
    """مسح بيانات الاستخراج من القاعدة بشكل آمن — النص المستخرج والجداول والمراسلات الداخلية.
    ستبقى سجلات الوثائق (الاسم، الموضوع، إلخ) ويمكن إعادة الاستخراج لاحقاً."""
    conn = get_connection()
    cur = conn.cursor()
    try:
        cur.execute("SELECT COUNT(*) FROM document_content WHERE (extracted_text IS NOT NULL AND extracted_text != '') OR tables_json IS NOT NULL")
        had_content = cur.fetchone()[0]
        cur.execute("SELECT COUNT(*) FROM document_items")
        items_count = cur.fetchone()[0]

        # مسح النص المستخرج والجداول
        cur.execute("UPDATE document_content SET extracted_text = '', tables_json = NULL")
        # مسح FTS المراسلات ثم المراسلات
        cur.execute("DELETE FROM document_items_fts")
        cur.execute("DELETE FROM document_items")
        # تحديث FTS الوثائق — إفراغ عمود المحتوى
        cur.execute("SELECT id, filename, COALESCE(doc_number,''), COALESCE(subject,''), COALESCE(details,'') FROM documents")
        for row in cur.fetchall():
            doc_id, filename, doc_number, subject, details = row
            cur.execute("DELETE FROM documents_fts WHERE doc_id = ?", (doc_id,))
            cur.execute(
                "INSERT INTO documents_fts(doc_id, filename, doc_number, subject, details, content) VALUES (?, ?, ?, ?, ?, '')",
                (doc_id, filename, doc_number, subject, details),
            )
        conn.commit()
        try:
            from simple_cache import invalidate_prefix
            invalidate_prefix("")
        except Exception:
            pass
        log_action("clear_extraction", details=f"cleared_content={had_content}, items={items_count}")
        return {"ok": True, "cleared_documents_with_text": had_content, "cleared_items": items_count}
    except Exception as e:
        conn.rollback()
        http_error(ErrorCode.INTERNAL, str(e)[:200], 500)
    finally:
        conn.close()


def clear_all_extracted_data():
    """مسح كل البيانات المستخرجة. يُنشأ نسخة احتياطية تلقائياً قبل المسح."""
    conn = get_connection()
    cur = conn.cursor()
    try:
        cur.execute("SELECT COUNT(*) FROM documents")
        docs_count = cur.fetchone()[0]
        backup_filename = None
        try:
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            backup_path = DATA_DIR / ("koc_docs_backup_before_clear_%s.db" % stamp)
            shutil.copy2(DB_PATH, backup_path)
            backup_filename = backup_path.name
            log_action("backup_before_clear", details=str(backup_path))
        except Exception as e:
            log_action("backup_before_clear_failed", details=str(e)[:150])
        cur.execute("DELETE FROM document_items_fts")
        cur.execute("DELETE FROM document_items")
        cur.execute("DELETE FROM document_links")
        cur.execute("DELETE FROM document_subjects")
        cur.execute("DELETE FROM document_content")
        cur.execute("DELETE FROM documents_fts")
        cur.execute("DELETE FROM documents")
        cur.execute("DELETE FROM subjects")
        cur.execute("DELETE FROM processing_log")
        conn.commit()
        try:
            from simple_cache import invalidate_prefix
            invalidate_prefix("")
        except Exception:
            pass
        log_action("clear_all_data", details=f"documents_removed={docs_count}")
        return {"ok": True, "documents_removed": docs_count, "backup_filename": backup_filename}
    except Exception as e:
        conn.rollback()
        http_error(ErrorCode.INTERNAL, str(e)[:200], 500)
    finally:
        conn.close()


@router.post("/admin/clear-all-data")
def api_clear_all_data(_: dict = Depends(require_admin)):
    return clear_all_extracted_data()


@router.post("/backup")
def backup_database(_: dict = Depends(require_admin)):
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_path = DATA_DIR / ("koc_docs_backup_%s.db" % stamp)
    shutil.copy2(DB_PATH, backup_path)
    log_action("backup", details=str(backup_path))
    return {"ok": True, "path": str(backup_path), "filename": backup_path.name}

@router.get("/backup/list")
def list_backups(_: dict = Depends(require_admin)):
    backups = []
    for p in sorted(DATA_DIR.glob("koc_docs_backup_*.db"), reverse=True):
        stat = p.stat()
        backups.append({"filename": p.name, "path": str(p), "size_kb": round(stat.st_size / 1024), "modified": stat.st_mtime})
    return {"backups": backups[:20]}

@router.post("/backup/restore")
def restore_backup(filename: str = Query(...), _: dict = Depends(require_admin)):
    if ".." in filename or "/" in filename or "\\" in filename or "koc_docs_backup_" not in filename:
        http_error(ErrorCode.BAD_REQUEST, "ملف النسخة الاحتياطية غير صالح", 400)
    path = (DATA_DIR / filename).resolve()
    if not path.exists() or not str(path).startswith(str(DATA_DIR.resolve())):
        http_error(ErrorCode.BAD_REQUEST, "ملف النسخة الاحتياطية غير صالح", 400)
    shutil.copy2(path, DB_PATH)
    log_action("restore", details=filename)
    return {"ok": True, "message": "Restored. Restart the app."}


# --- Admin: Members (add/remove users) ---
class CreateMemberBody(BaseModel):
    username: str
    password: str


@router.get("/admin/members")
def list_members(_: dict = Depends(require_admin)):
    """قائمة المستخدمين (للمسؤول فقط)."""
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute("SELECT id, username, display_name, is_admin, created_at FROM users ORDER BY id")
        rows = cur.fetchall()
        return [{"id": r[0], "username": r[1], "display_name": r[2] or r[1], "is_admin": bool(r[3]), "created_at": r[4]} for r in rows]
    finally:
        conn.close()


@router.post("/admin/members")
def create_member(body: CreateMemberBody, _: dict = Depends(require_admin)):
    """إضافة عضو جديد (للمسؤول فقط)."""
    from auth_utils import hash_password
    username = (body.username or "").strip()
    password = body.password or ""
    if not username or not password:
        raise HTTPException(status_code=400, detail="اسم المستخدم وكلمة المرور مطلوبان")
    if len(username) < 2:
        raise HTTPException(status_code=400, detail="اسم المستخدم قصير جداً")
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute("SELECT 1 FROM users WHERE username = ?", (username,))
        if cur.fetchone():
            raise HTTPException(status_code=400, detail="اسم المستخدم مستخدم مسبقاً")
        salt, pwd_hash = hash_password(password)
        cur.execute("INSERT INTO users (username, password_hash, salt, is_admin) VALUES (?, ?, ?, 0)", (username, pwd_hash, salt))
        conn.commit()
        uid = cur.lastrowid
        log_action("member_created", details=f"username={username}")
        return {"ok": True, "id": uid, "username": username}
    finally:
        conn.close()


@router.delete("/admin/members/{user_id:int}")
def delete_member(user_id: int, request: Request, _: dict = Depends(require_admin)):
    """حذف عضو (للمسؤول فقط). لا يمكن حذف نفسك."""
    current = request.state.user
    if current["id"] == user_id:
        raise HTTPException(status_code=400, detail="لا يمكن حذف حسابك أنت")
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute("SELECT username FROM users WHERE id = ?", (user_id,))
        row = cur.fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="المستخدم غير موجود")
        cur.execute("DELETE FROM sessions WHERE user_id = ?", (user_id,))
        cur.execute("DELETE FROM users WHERE id = ?", (user_id,))
        conn.commit()
        log_action("member_deleted", details=f"user_id={user_id}")
        return {"ok": True}
    finally:
        conn.close()
