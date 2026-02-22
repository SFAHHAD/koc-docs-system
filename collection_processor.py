"""
KOC Docs - معالجة المجموعة مع تتبع التقدم
استخراج نص، مواضيع، ترتيب. يدعم callback للتقدم والوقت المقدر.
"""
import json
import re
import time
from pathlib import Path
from collections import defaultdict
from config import PDF_FOLDER, DATA_DIR
from database import get_connection, init_db
from pdf_extractor import (
    extract_pdf_content,
    extract_doc_number,
    prepare_ocr_for_collection,
    extract_doc_number_from_content,
    extract_date_from_text,
    split_into_correspondences,
    extract_referenced_doc_numbers,
)
from logger import log

# مخزن التقدم للمعالجة الجارية
_progress = {
    "running": False,
    "current": 0,
    "total": 0,
    "percent": 0,
    "current_file": "",
    "with_text": 0,
    "started_at": 0,
    "eta_seconds": 0,
    "status": "",
    "error": None,
    "phase": "",  # init | loading_ocr | processing
    "last_files": [],  # آخر الملفات المعالجة (سجل)
    "run_summary": "",  # ملخص التشغيل مع النسبة
}
_collection_cancel_requested = False


def request_collection_cancel():
    """طلب إلغاء المعالجة."""
    global _collection_cancel_requested
    _collection_cancel_requested = True


def _check_cancel():
    return _collection_cancel_requested


def _commit_with_retry(conn, max_retries=5):
    """إعادة المحاولة عند قفل قاعدة البيانات (database is locked)."""
    import sqlite3
    for attempt in range(max_retries):
        try:
            conn.commit()
            return
        except sqlite3.OperationalError as e:
            if "locked" in str(e).lower() or "busy" in str(e).lower():
                if attempt < max_retries - 1:
                    time.sleep(1.0 * (attempt + 1))
                else:
                    log.warning("Database locked after %d retries: %s", max_retries, str(e)[:80])
                    raise
            else:
                raise


_PROGRESS_FILE = DATA_DIR / "collection_progress.json"


def _save_progress():
    """حفظ التقدم في ملف — يضمن ظهور التحديثات من أي عملية."""
    try:
        p = dict(_progress)
        p["elapsed_seconds"] = int(time.time() - p.get("started_at", 0)) if p.get("started_at") else 0
        with open(_PROGRESS_FILE, "w", encoding="utf-8") as f:
            json.dump(p, f, ensure_ascii=False)
    except Exception:
        pass


def get_progress():
    """قراءة التقدم — من الملف إن وُجد وحديث، وإلا من الذاكرة."""
    try:
        if _PROGRESS_FILE.exists():
            with open(_PROGRESS_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            if data.get("running") or (time.time() - _PROGRESS_FILE.stat().st_mtime) < 300:
                return data
    except Exception:
        pass
    out = dict(_progress)
    out["elapsed_seconds"] = int(time.time() - out.get("started_at", 0)) if out.get("started_at") else 0
    return out


def _call_ai_collection(prompt: str) -> str:
    from ai_service import configure, _call_ai
    from config import GEMINI_API_KEY, HTTP_PROXY, HTTPS_PROXY
    from settings_store import get_user_settings
    prefs = get_user_settings()
    gemini_key = (prefs.get("gemini_api_key") or "").strip() or GEMINI_API_KEY or None
    configure(gemini_api_key=gemini_key, gemini_model=prefs.get("gemini_model"), http_proxy=HTTP_PROXY or None, https_proxy=HTTPS_PROXY or None)
    r, _ = _call_ai(prompt)
    return r or ""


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


def _update_items_fts(cur, item_id: int):
    cur.execute("""
        SELECT id, COALESCE(subject,''), COALESCE(details,''), COALESCE(extracted_text,'')
        FROM document_items WHERE id = ?
    """, (item_id,))
    r = cur.fetchone()
    if not r:
        return
    cur.execute("DELETE FROM document_items_fts WHERE item_id = ?", (item_id,))
    cur.execute("""
        INSERT INTO document_items_fts(item_id, subject, details, content)
        VALUES(?,?,?,?)
    """, (r[0], r[1], r[2], r[3]))


def _extract_with_retry(pdf_path, max_retries: int = 2):
    """استخراج النص مع إعادة المحاولة عند الفشل."""
    last_err = None
    for attempt in range(max_retries + 1):
        try:
            return extract_pdf_content(pdf_path)
        except Exception as e:
            last_err = e
            if attempt < max_retries:
                log.warning(f"Retry {attempt + 1}/{max_retries} for {pdf_path.name}: {e}")
                time.sleep(1)
    raise last_err


def run_collection_full_process(progress_callback=None):
    """
    معالجة كاملة مع تتبع التقدم.
    progress_callback(current, total, current_file, with_text, eta_seconds)
    """
    global _progress, _collection_cancel_requested
    _collection_cancel_requested = False
    from ai_service import configure, analyze_document, refine_extracted_text, extract_subjects_from_text
    from config import GEMINI_API_KEY, HTTP_PROXY, HTTPS_PROXY
    from settings_store import get_user_settings
    prefs = get_user_settings()
    from config import AUTO_REFINE_TEXT
    init_db()
    gemini_key = (prefs.get("gemini_api_key") or "").strip() or GEMINI_API_KEY or None
    configure(gemini_api_key=gemini_key, gemini_model=prefs.get("gemini_model"), http_proxy=HTTP_PROXY or None, https_proxy=HTTPS_PROXY or None)

    _progress["running"] = True
    _progress["error"] = None
    _progress["started_at"] = time.time()
    _progress["status"] = "جاري البحث عن ملفات PDF..."
    _progress["current_file"] = str(PDF_FOLDER)
    _progress["phase"] = "init"
    _progress["phase_label"] = "جاري التحضير..."
    _progress["run_summary"] = "جاري التحضير... 0%"
    _progress["last_files"] = []
    _save_progress()

    conn = get_connection()
    cur = conn.cursor()

    def sort_key(p):
        n = extract_doc_number(p.name)
        try:
            return (str(p.parent.name), int(str(n).split("-")[0]) if str(n).split("-")[0].isdigit() else 0)
        except (ValueError, IndexError):
            return (str(p.parent.name), p.name)

    try:
        pdfs = sorted(PDF_FOLDER.rglob("*.pdf"), key=sort_key)
    except Exception as e:
        _progress["running"] = False
        _progress["error"] = f"خطأ في قراءة المجلد: {str(e)[:150]}"
        _progress["status"] = "خطأ"
        _save_progress()
        log.exception("rglob failed")
        raise
    total = len(pdfs)
    _progress["total"] = total
    _progress["current"] = 0
    _progress["percent"] = 0
    _save_progress()
    if total == 0:
        _progress["running"] = False
        _progress["status"] = "لم يُعثر على ملفات PDF"
        _progress["error"] = "لم يُعثر على ملفات PDF في المجلد. تحقق من pdf_folder في config.yaml"
        _save_progress()
        return {"processed": 0, "with_text": 0, "total_documents": 0, "total_pdfs": 0, "links": {}}

    _progress["phase"] = "loading_ocr"
    _progress["status"] = "جاري التحضير..."
    _progress["current_file"] = "جاري التحضير..."
    _save_progress()
    ocr_err = prepare_ocr_for_collection()
    if ocr_err:
        _progress["running"] = False
        _progress["error"] = ocr_err
        _progress["status"] = "خطأ"
        _save_progress()
        return {"processed": 0, "with_text": 0, "total_documents": 0, "total_pdfs": 0, "links": {}}
    _progress["current_file"] = ""
    _progress["phase"] = "processing"
    _save_progress()

    docs_processed = []
    times = []

    try:
        for i, pdf_path in enumerate(pdfs):
            if _check_cancel():
                _commit_with_retry(conn)
                _progress["running"] = False
                _progress["status"] = "تم الإلغاء"
                _progress["error"] = "تم إلغاء المعالجة من قبل المستخدم"
                _save_progress()
                return {"processed": len(docs_processed), "with_text": sum(1 for d in docs_processed if d.get("text")), "total_documents": 0, "total_pdfs": total, "links": {}, "cancelled": True}
            t0 = time.time()
            try:
                rel = pdf_path.relative_to(PDF_FOLDER)
            except ValueError:
                rel = Path(pdf_path.name)
            fn = str(rel).replace("\\", "/")

            _progress["current"] = i + 1
            _progress["current_file"] = fn
            _progress["percent"] = round(100 * (i + 1) / total) if total else 0
            if times:
                avg = sum(times) / len(times)
                remaining = total - (i + 1)
                _progress["eta_seconds"] = int(avg * remaining)
            else:
                _progress["eta_seconds"] = 0
            _progress["status"] = f"جاري معالجة {i+1}/{total} ({_progress['percent']}%)"
            _save_progress()

            if progress_callback:
                progress_callback(i + 1, total, fn, _progress["with_text"], _progress["eta_seconds"])
            _progress["phase"] = "extraction"
            _progress["phase_label"] = "استخراج نص وتحليل (OCR قد يستغرق وقتاً)"
            _progress["current_file"] = f"{fn} — جاري استخراج النص..."
            _save_progress()

            try:
                content = _extract_with_retry(pdf_path)
            except Exception as ex:
                log.warning(f"Failed to extract {fn}: {ex}")
                content = {"text": "", "tables": [], "extraction_method": None}
            if len(_progress.get("last_files", [])) >= 10:
                _progress["last_files"] = _progress["last_files"][-9:]
            txt = (content.get("text") or "").strip()
            ok = bool(txt)
            _progress["last_files"].append({"file": fn, "ok": ok})
            if ok:
                _progress.pop("extraction_hint", None)
            elif i >= 2:
                _progress["extraction_hint"] = "ملفات ممسوحة. يُثبّت EasyOCR تلقائياً عند المعالجة. إن لم ينجح: pip install easyocr ثم إجراءات → معالجة المجموعة"
            if txt and AUTO_REFINE_TEXT and len(txt) >= 40:
                try:
                    refined = refine_extracted_text(txt)
                    if refined and len(refined) > 25:
                        txt = refined
                        log.info(f"Refined text for {fn}")
                except Exception as ex:
                    log.warning(f"Refine {fn}: {ex}")
            doc_num_from_content = extract_doc_number_from_content(txt) if txt else ""
            doc_num_from_file = extract_doc_number(pdf_path.name)
            doc_num = (doc_num_from_content or doc_num_from_file or "").strip() or doc_num_from_file
            method = content.get("extraction_method", "none")
            if txt:
                log.info(f"Extracted {len(txt)} chars from {fn} ({method})")
            else:
                log.warning(f"No text from {fn} - try: pip install easyocr")

            subject = (content.get("subject", "") or "").strip()[:200]
            details = (content.get("details", "") or "").strip()[:500]
            doc_date = content.get("document_date", "") or extract_date_from_text(txt) or None
            doc_date = doc_date if (doc_date and re.match(r"^\d{4}-\d{2}-\d{2}$", str(doc_date))) else None
            doc_type = "memo"

            if txt and (not subject or not details):
                try:
                    analysis = analyze_document(txt, fn)
                    doc_type = analysis.get("doc_type", "memo")
                    if not subject:
                        subject = analysis.get("subject", "") or ""
                    if not details:
                        details = analysis.get("details", "") or ""
                except Exception as ex:
                    log.warning(f"AI {fn}: {ex}")

            existing = cur.execute("SELECT id FROM documents WHERE filename = ?", (fn,)).fetchone()
            if existing:
                doc_id = existing[0]
                cur.execute("""
                    UPDATE documents SET doc_number=?, doc_type=?, subject=?, details=?, document_date=?
                    WHERE id=?
                """, (doc_num, doc_type, subject, details, doc_date or None, doc_id))
            else:
                cur.execute("""
                    INSERT INTO documents (filename, doc_number, doc_type, subject, details, date_added, document_date)
                    VALUES (?, ?, ?, ?, ?, datetime('now'), ?)
                """, (fn, doc_num, doc_type, subject, details, doc_date or None))
                doc_id = cur.lastrowid

            tables_json = json.dumps(content.get("tables", []), ensure_ascii=False, default=str) if content.get("tables") else None
            cur.execute("""
                INSERT OR REPLACE INTO document_content (document_id, extracted_text, tables_json)
                VALUES (?, ?, ?)
            """, (doc_id, txt or "", tables_json))
            _update_fts(cur, doc_id)

            # فصل المراسلات داخل الملف (فحص المحتوى وليس اسم الملف)
            cur.execute("DELETE FROM document_items WHERE document_id = ?", (doc_id,))
            items_list = split_into_correspondences(txt) if txt else []
            for idx, item in enumerate(items_list):
                item_subj = item.get("subject", "")
                item_date = item.get("document_date", "")
                item_type = item.get("doc_type", "memo")
                item_txt = (item.get("extracted_text", "") or "")[:50000]
                item_details = (item.get("details", "") or "")[:2000]
                if txt and (not item_subj or not item_details) and item_txt:
                    try:
                        analysis = analyze_document(item_txt[:3000], fn)
                        item_type = analysis.get("doc_type", item_type)
                        if not item_subj:
                            item_subj = analysis.get("subject", "") or ""
                        if not item_details:
                            item_details = analysis.get("details", "") or item_details
                    except Exception:
                        pass
                cur.execute("""
                    INSERT INTO document_items (document_id, item_index, subject, doc_type, document_date, details, extracted_text)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                """, (doc_id, idx, item_subj, item_type, item_date or None, item_details, item_txt))
                item_id = cur.lastrowid
                _update_items_fts(cur, item_id)

            _commit_with_retry(conn)

            docs_processed.append({
                "id": doc_id,
                "filename": fn,
                "doc_number": doc_num,
                "subject": subject,
                "text": txt[:2000],
                "full_text": txt or "",
                "document_date": doc_date,
            })
            _progress["with_text"] = sum(1 for d in docs_processed if d.get("text"))
            done = len(docs_processed)
            _progress["percent"] = round(100 * done / total) if total else 0
            pct_t = round(100 * _progress["with_text"] / done) if done else 0
            _progress["run_summary"] = f"تم {done} من {total} ({_progress['percent']}%) — وثائق مستخرَج منها النص: {_progress['with_text']} ({pct_t}%)"
            _save_progress()
            times.append(time.time() - t0)
            if len(times) > 5:
                times.pop(0)

        _commit_with_retry(conn)
        try:
            from simple_cache import invalidate_prefix
            invalidate_prefix("stats")
            invalidate_prefix("corpus")
            invalidate_prefix("timeline")
        except Exception:
            pass

        _progress["phase"] = "linking"
        _progress["phase_label"] = "ربط الوثائق من المحتوى والمراجع"
        _progress["status"] = "جاري تنظيم المواضيع والربط من المحتوى..."

        cur.execute("DELETE FROM document_links")
        doc_num_to_id = {}
        for d in docs_processed:
            num = (d.get("doc_number") or "").strip()
            if num:
                doc_num_to_id[num] = d["id"]
                for part in re.split(r"[\s\-]+", num):
                    if part.isdigit():
                        doc_num_to_id[part] = d["id"]
        for d in docs_processed:
            content_num = extract_doc_number_from_content(d.get("full_text", "") or d.get("text", "") or "")
            if content_num.strip():
                doc_num_to_id[content_num.strip()] = d["id"]
                for part in re.split(r"[\s\-]+", content_num):
                    if part.isdigit():
                        doc_num_to_id[part] = d["id"]

        ref_links = 0
        for d in docs_processed:
            refs = extract_referenced_doc_numbers(d.get("full_text", ""), exclude_self=d.get("doc_number", ""))
            for ref in refs:
                tid = doc_num_to_id.get(ref) or doc_num_to_id.get(ref.replace(" ", "-"))
                if tid and tid != d["id"]:
                    try:
                        cur.execute("INSERT OR IGNORE INTO document_links (source_id, target_id, link_type, notes) VALUES (?, ?, ?, ?)",
                                    (d["id"], tid, "references", "إشارة من المحتوى"))
                        if cur.rowcount:
                            ref_links += 1
                    except Exception:
                        pass

        all_text = " ".join(d.get("text", "") for d in docs_processed[:25] if d.get("text"))
        if all_text and len(all_text) > 100:
            prompt = f"""مجموعة وثائق اتحاد KOC. استخرج المواضيع الرئيسية.
النص: ---\n{all_text[:4000]}\n---
رد JSON: {{"topics": ["موضوع1", "موضوع2", ...]}}"""
            try:
                result = _call_ai_collection(prompt)
                match = re.search(r'\{[\s\S]*?\}', result)
                if match:
                    data = json.loads(match.group())
                    for t in data.get("topics", data.get("مواضيع", []))[:25]:
                        t = str(t).strip()[:80]
                        if t:
                            cur.execute("INSERT OR IGNORE INTO subjects (name) VALUES (?)", (t,))
            except Exception as ex:
                log.warning(f"Topics: {ex}")

        _commit_with_retry(conn)
        _progress["phase"] = "subjects"
        _progress["phase_label"] = "استخراج المواضيع وتصنيف الوثائق"
        _progress["status"] = "جاري تنظيم المواضيع..."
        _save_progress()
        cur.execute("DELETE FROM document_subjects")
        subject_name_to_id = {r[0]: r[1] for r in cur.execute("SELECT name, id FROM subjects").fetchall()}

        for d in docs_processed:
            text = (d.get("subject", "") or "") + " " + (d.get("full_text", "") or d.get("text", "") or "")
            if not text.strip():
                continue
            topics = extract_subjects_from_text(text)
            if not topics and d.get("subject"):
                topics = [d["subject"][:50]]
            for name in topics:
                name = str(name).strip()[:80]
                if not name:
                    continue
                cur.execute("INSERT OR IGNORE INTO subjects (name) VALUES (?)", (name,))
                row = cur.execute("SELECT id FROM subjects WHERE name = ?", (name,)).fetchone()
                if row:
                    cur.execute("INSERT OR IGNORE INTO document_subjects VALUES (?, ?)", (d["id"], row[0]))

        def _seq_sort_key(d):
            date = d.get("document_date") or "9999-12-31"
            num = d.get("doc_number") or ""
            try:
                num_val = int(re.sub(r"\D", "", num)[:8] or "999999")
            except (ValueError, TypeError):
                num_val = 999999
            return (date, num_val, d["id"])
        sorted_docs = sorted(docs_processed, key=_seq_sort_key)
        seq_links = 0
        for i in range(len(sorted_docs) - 1):
            a, b = sorted_docs[i]["id"], sorted_docs[i + 1]["id"]
            try:
                cur.execute("INSERT OR IGNORE INTO document_links (source_id, target_id, link_type, notes) VALUES (?, ?, ?, ?)",
                            (a, b, "sequence", "تسلسل من التاريخ المستخرج"))
                if cur.rowcount:
                    seq_links += 1
            except Exception:
                pass

        topic_links = 0
        cur.execute("SELECT document_id, subject_id FROM document_subjects")
        subj_pairs = cur.fetchall()
        doc_subjects = defaultdict(set)
        for did, sid in subj_pairs:
            doc_subjects[sid].add(did)
        for sid, doc_ids in doc_subjects.items():
            doc_list = sorted(doc_ids)
            for i in range(len(doc_list) - 1):
                for j in range(i + 1, min(i + 4, len(doc_list))):
                    try:
                        cur.execute("INSERT OR IGNORE INTO document_links (source_id, target_id, link_type, notes) VALUES (?, ?, ?, ?)",
                                    (doc_list[i], doc_list[j], "topic", "موضوع مشترك"))
                        if cur.rowcount:
                            topic_links += 1
                    except Exception:
                        pass

        _commit_with_retry(conn)
        cur.execute("SELECT COUNT(*) FROM documents")
        total_docs = cur.fetchone()[0]
        conn.close()

        with_text = sum(1 for d in docs_processed if d.get("text"))
        conn2 = get_connection()
        cur2 = conn2.cursor()
        total_links = ref_links + seq_links + topic_links
        cur2.execute("""
            INSERT INTO processing_log (run_at, imported, analyzed, links_created, status)
            VALUES (datetime('now'), ?, ?, ?, ?)
        """, (len(docs_processed), with_text, total_links, f"ref={ref_links} seq={seq_links} topic={topic_links}"))
        conn2.commit()
        conn2.close()

        pct_with_text = round(100 * with_text / len(docs_processed)) if docs_processed else 0
        _progress["running"] = False
        _progress["status"] = "تم"
        _progress["eta_seconds"] = 0
        _progress["percent"] = 100
        _progress["run_summary"] = f"ملخص: تم استخراج {len(docs_processed)} وثيقة. {with_text} تحتوي على نص ({pct_with_text}%). تم إنشاء {total_links} ربط (مراجع: {ref_links}، تسلسل: {seq_links}، موضوع: {topic_links})."
        _save_progress()

        return {
            "processed": len(docs_processed),
            "with_text": with_text,
            "total_documents": total_docs,
            "total_pdfs": len(pdfs),
            "links": {"references": ref_links, "sequence": seq_links, "topic": topic_links},
            "run_summary": _progress["run_summary"],
            "percent_with_text": pct_with_text,
        }
    except Exception as e:
        _progress["running"] = False
        err_msg = str(e)[:300]
        if "Gemini" in err_msg or "429" in err_msg or "API" in err_msg:
            _progress["error"] = f"فشل الاتصال بالذكاء الاصطناعي. تحقق من مفتاح Gemini والإنترنت. ({err_msg})"
        elif "locked" in err_msg.lower() or "database" in err_msg.lower():
            _progress["error"] = f"قاعدة البيانات مشغولة. جرّب مرة أخرى. ({err_msg})"
        else:
            _progress["error"] = err_msg
        _progress["status"] = "خطأ"
        _progress["phase_label"] = "توقفت المعالجة بسبب خطأ"
        _save_progress()
        log.exception("Collection failed")
        raise
