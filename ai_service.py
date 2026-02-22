"""
KOC Docs - AI Service (Gemini only)
Chat with corpus, document analysis, topic extraction via Google Gemini.
"""
import json
import re
import time

AI_AVAILABLE = False
_http_proxy = ""
_https_proxy = ""
_gemini_api_key = ""
_gemini_model = "gemini-2.5-flash"

def configure(gemini_api_key: str = None, http_proxy: str = None, https_proxy: str = None, gemini_model: str = None, **kwargs):
    """Configure AI: only Gemini is used. Pass gemini_api_key and optional gemini_model from settings."""
    global AI_AVAILABLE, _http_proxy, _https_proxy, _gemini_api_key, _gemini_model
    if gemini_api_key is not None:
        _gemini_api_key = (gemini_api_key or "").strip()
    if gemini_model is not None and str(gemini_model).strip():
        _gemini_model = str(gemini_model).strip()
    elif gemini_model is not None:
        _gemini_model = "gemini-2.5-flash"
    if http_proxy is not None:
        _http_proxy = (http_proxy or "").strip()
    if https_proxy is not None:
        _https_proxy = (https_proxy or http_proxy or "").strip()
    AI_AVAILABLE = _check_ai_available()

def is_ai_available() -> bool:
    return _check_ai_available()

def test_connection() -> tuple:
    """Returns (ok: bool, error: str or None). Tests actual API call."""
    resp, err = _call_ai("Say hello in one word.")
    return (bool(resp and not resp.startswith("ERROR")), err)


def test_provider(provider: str = "gemini") -> dict:
    """Test Gemini connection. Returns {provider, ok, message, error}."""
    from settings_store import get_user_settings
    prefs = get_user_settings()
    key = (prefs.get("gemini_api_key") or "").strip()
    if not key:
        return {"provider": "gemini", "ok": False, "message": None, "error": "أضف مفتاح Gemini من الإعدادات (aistudio.google.com)"}
    configure(gemini_api_key=key, gemini_model=prefs.get("gemini_model"))
    ok, err = test_connection()
    return {"provider": "gemini", "ok": ok, "message": "Gemini يعمل" if ok else None, "error": None if ok else err}

def _check_ai_available() -> bool:
    return bool(_gemini_api_key)

def _proxy_opener():
    """Build urlopen with optional proxy."""
    import urllib.request
    proxies = {}
    if _https_proxy:
        proxies["https"] = _https_proxy
    if _http_proxy:
        proxies["http"] = _http_proxy
    if proxies:
        proxy_handler = urllib.request.ProxyHandler(proxies)
        return urllib.request.build_opener(proxy_handler).open
    return urllib.request.urlopen

def _friendly_connection_hint(err_str: str) -> str:
    """رسالة عربية مفهومة عند فشل الاتصال."""
    s = (err_str or "").lower()
    if "10061" in s or "connection refused" in s or "no connection could be made" in s or "actively refused" in s:
        return "الاتصال مرفوض. تحقق من الإنترنت أو أضف بروكسي في config.yaml"
    if "timeout" in s or "timed out" in s:
        return "انقطع الاتصال (Timeout). تحقق من الإنترنت أو أضف بروكسي في config.yaml"
    if "401" in s or "unauthorized" in s or "403" in s:
        return "مفتاح Gemini غير صالح أو غير مفعّل. أنشئ مفتاحاً من aistudio.google.com"
    return err_str[:180] + ("..." if len(err_str) > 180 else "")

def _call_gemini(prompt: str, system: str = None) -> str:
    """استدعاء Google Gemini عبر REST API (generateContent). إعادة محاولة تلقائية عند 429 أو 5xx."""
    if not _gemini_api_key:
        return "ERROR: مفتاح Gemini غير مضبوط. أضفه من الإعدادات."
    import urllib.request
    import urllib.error
    model = _gemini_model or "gemini-2.5-flash"
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    payload = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {"maxOutputTokens": 1024, "temperature": 0.3}
    }
    if system:
        payload["systemInstruction"] = {"parts": [{"text": system}]}
    data = json.dumps(payload).encode("utf-8")
    last_err = ""
    for attempt in range(3):
        try:
            req = urllib.request.Request(
                url,
                data=data,
                headers={"Content-Type": "application/json", "x-goog-api-key": _gemini_api_key},
                method="POST"
            )
            urlopen = _proxy_opener() if (_https_proxy or _http_proxy) else urllib.request.urlopen
            with urlopen(req, timeout=90) as r:
                out = json.loads(r.read().decode())
            for c in out.get("candidates", []):
                for p in c.get("content", {}).get("parts", []):
                    if "text" in p:
                        return (p["text"] or "").strip()
            return ""
        except urllib.error.HTTPError as e:
            body = ""
            try:
                body = e.read().decode()[:300]
            except Exception:
                pass
            last_err = f"ERROR: Gemini {e.code} {e.reason}: {body}"
            # إعادة المحاولة عند حد المعدل (429) أو خطأ خادم (5xx)
            if e.code == 429 or (e.code >= 500 and e.code < 600):
                if attempt < 2:
                    wait = 2 + (attempt * 2)
                    time.sleep(wait)
                    continue
            return last_err
        except Exception as e:
            return f"ERROR: {_friendly_connection_hint(str(e))}"
    return last_err or "ERROR: فشل بعد إعادة المحاولة"

def _call_ai(prompt: str, max_retries: int = 2, system: str = None) -> tuple:
    """Returns (response, error_hint). Uses Gemini only."""
    last_err = ""
    if _gemini_api_key:
        for _ in range(max_retries + 1):
            r = _call_gemini(prompt, system=system)
            if r and not r.startswith("ERROR"):
                return (r, None)
            if r and r.startswith("ERROR"):
                last_err = (r[6:120] + "...") if len(r) > 120 else r[6:]
    else:
        last_err = "أضف مفتاح Gemini من الإعدادات (إجراءات → إعدادات)"
    if last_err and ("10061" in last_err or "connection" in last_err.lower() or "error" in last_err.lower()):
        last_err = _friendly_connection_hint(last_err)
    return ("", (last_err or "")[:250])

def chat_with_corpus(query: str, context_texts: list, max_context: int = 12000, doc_count: int = 0, with_text_count: int = 0) -> str:
    """
    AI chat: answer user question based on corpus context.
    context_texts: list of (doc_label, text_snippet) from relevant docs
    لطلبات الملخص: استخراج عربي مباشر (بدون AI) لضمان العربية.
    """
    if not query or not query.strip():
        return "الرجاء طرح سؤال."
    query = query.strip()
    combined = "\n\n---\n\n".join([
        f"[{label}]\n{text[:2000]}" for label, text in context_texts[:15]
    ])[:max_context]
    if not combined.strip():
        if doc_count == 0:
            return "لا توجد وثائق. من القائمة: إجراءات → معالجة المجموعة"
        if with_text_count == 0:
            return "الوثائق موجودة لكن لم يُستخرج نص منها (ملفات ممسوحة). يُثبّت EasyOCR تلقائياً عند المعالجة. إن لم ينجح: pip install easyocr ثم إجراءات → معالجة المجموعة"
        return "لا يوجد محتوى للبحث فيه. قم بمعالجة المجموعة أولاً."

    # طلب ملخص: استخراج عربي مباشر بدون AI لضمان العربية (عربي أو إنجليزي)
    q_clean = query.replace(" ", "").lower()
    summary_keywords = [
        "لخص", "ملخص", "اعطنيملخص", "ماهوالملخص", "ملخصالمحتوى",
        "summary", "summarize", "summarise", "summarizethe",
        "تلخيص", "تلخص", "اعطنيملخص"
    ]
    if any(kw in q_clean for kw in summary_keywords) or query.strip().lower() in ("summary", "ملخص", "لخص"):
        summary = _extract_arabic_summary(combined, max_len=1200)
        if summary:
            return "ملخص المحتوى:\n\n" + summary
        return "لم يُعثر على نص عربي كافٍ للملخص. جرّب البحث في مواضيع محددة."

    system = "أنت مساعد وثائق. اكتب إجابتك بالعربية الفصحى فقط. ممنوع الإنجليزية. ابدأ بجملة عربية."
    prompt = f"""وثائق اتحاد KOC:

{combined}

سؤال: {query}

أجب بالعربية فقط."""
    result, err_hint = _call_ai(prompt, system=system)
    if not result:
        return f"عذراً، لم أستطع الإجابة. {err_hint or 'أضف مفتاح Gemini من الإعدادات.'}"
    s = result.strip()
    if not _is_response_arabic(s):
        extract = _extract_arabic_summary(combined, max_len=800)
        return extract if extract else "المحتوى بالعربية:\n\n" + combined[:600] + ("..." if len(combined) > 600 else "")
    return s

def refine_extracted_text(raw_text: str, max_input: int = 8000) -> str:
    """
    تحسين النص المستخرج تلقائياً بالذكاء الاصطناعي.
    ينظف التنسيق، يصلح أخطاء OCR، وينظم الفقرات ليكون واضحاً وقابلاً للفهم.
    يُرجع النص الأصلي إذا فشل الـ AI أو كان النص قصيراً جداً.
    """
    txt = (raw_text or "").strip()
    if len(txt) < 35:
        return txt
    chunk = txt[:max_input]
    system = "أنت محرر نصوص عربية. مهمتك: 1) إصلاح أخطاء OCR والمسح الضوئي 2) تصحيح الإملاء 3) تنظيم الفقرات 4) إزالة الرموز الغريبة. أعد النص المحسّن فقط بدون تعليقات أو شرح. لا تخترع محتوى."
    prompt = f"""النص المستخرج (قد يحتوي أخطاء OCR أو تنسيق سيء):

{chunk}

أعد كتابة النص منسقاً ومصححاً بالعربية:"""
    result, _ = _call_ai(prompt, system=system)
    if not result or result.startswith("ERROR") or len(result.strip()) < 30:
        return txt
    refined = result.strip()
    if not _is_response_arabic(refined, threshold=0.35):
        return txt
    if len(txt) > max_input:
        refined += "\n\n" + txt[max_input:]
    return refined


def analyze_document(extracted_text: str, filename: str = "") -> dict:
    text_preview = (extracted_text[:3000] if extracted_text else "").strip()
    fallback = _fallback_analyze(extracted_text or "")
    if not text_preview:
        return fallback

    system = "أنت محلل وثائق اتحاد KOC. رد بصيغة JSON فقط بدون أي نص أو markdown. القاعدة: subject و details بالعربية الفصحى فقط. doc_type: memo أو meeting أو report."
    prompt = f"""حلل هذا النص من وثيقة KOC.

النص:
---
{text_preview}
---

أعد كائن JSON فقط بهذا الشكل (بدون ``` أو أي نص آخر):
{{"doc_type":"memo","subject":"الموضوع الرئيسي","details":"ملخص قصير 1-2 جملة"}}
doc_type = memo (مذكرة) أو meeting (اجتماع) أو report (تقرير)"""
    result, _ = _call_ai(prompt, system=system)
    if result:
        try:
            raw = result.strip()
            raw = re.sub(r"^[^{]*", "", raw)
            raw = re.sub(r"[^{]*$", "", raw)
            match = re.search(r'\{[^{}]*(?:\{[^{}]*\}[^{}]*)*\}', raw)
            if not match:
                match = re.search(r'\{[^{}]*\}', raw)
            if match:
                data = json.loads(match.group())
                doc_type = str(data.get("doc_type", "memo")).strip().lower()
                if doc_type not in ("memo", "meeting", "report"):
                    doc_type = "memo"
                subject = _sanitize_ai_text(str(data.get("subject", ""))[:200])
                details = _sanitize_ai_text(str(data.get("details", ""))[:500])
                if subject or details:
                    return {
                        "doc_type": doc_type,
                        "subject": subject or fallback.get("subject", ""),
                        "details": details or fallback.get("details", "")
                    }
        except (json.JSONDecodeError, KeyError, TypeError):
            pass
    return fallback

def _sanitize_ai_text(s: str) -> str:
    """تنظيف نص الـ AI من الأحرف غير الصالحة."""
    if not s or not s.strip():
        return ""
    s = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s

def _fallback_analyze(text: str) -> dict:
    text = text or ""
    doc_type = "memo"
    low = text.lower()
    if any(w in low for w in ["محضر", "اجتماع", "meeting"]):
        doc_type = "meeting"
    elif any(w in low for w in ["تقرير", "report"]):
        doc_type = "report"
    lines = [l.strip() for l in text.split("\n") if l.strip()][:5]
    subject = lines[0][:150] if lines else ""
    details = " ".join(lines[:3])[:400] if lines else ""
    return {"doc_type": doc_type, "subject": subject, "details": details}

def _is_response_arabic(text: str, threshold: float = 0.6) -> bool:
    """التحقق من أن النص عربي (نسبة الحروف العربية)."""
    if not text or len(text) < 20:
        return False
    sample = text[:600]
    arabic = sum(1 for c in sample if '\u0600' <= c <= '\u06FF' or '\u0750' <= c <= '\u077F')
    total = sum(1 for c in sample if c.isalpha())
    return total == 0 or (arabic / total) >= threshold

def _extract_arabic_summary(combined: str, max_len: int = 1100) -> str:
    """ملخص من النص مباشرة — باللغة العربية فقط، بدون AI."""
    if not combined or len(combined.strip()) < 30:
        return ""
    text = combined.replace("\r", "\n").strip()
    lines = [l.strip() for l in text.split("\n") if len(l.strip()) > 25]
    paras = []
    current = []
    for line in lines:
        arabic_count = sum(1 for c in line if '\u0600' <= c <= '\u06FF' or '\u0750' <= c <= '\u077F')
        if arabic_count > len(line) * 0.25:
            current.append(line)
        elif current:
            paras.append(" ".join(current))
            current = []
    if current:
        paras.append(" ".join(current))
    if paras:
        out = ""
        for p in paras[:4]:
            if len(out) + len(p) > max_len:
                out += p[: max_len - len(out) - 15].rstrip() + "..."
                break
            out += p + "\n\n"
        return out.strip()
    chunk = text[:max_len]
    if any('\u0600' <= c <= '\u06FF' for c in chunk):
        return chunk
    return ""

def summarize_corpus(texts: list, max_chars: int = 15000) -> str:
    """ملخص المحتوى — باللغة العربية فقط. يستخرج من النص مباشرة (بدون AI) لضمان العربية."""
    combined = "\n\n---\n\n".join(t[:1500] for t in texts[:25])[:max_chars]
    if not combined.strip():
        return ""
    summary = _extract_arabic_summary(combined)
    return summary if summary else "تم تحميل الوثائق. لتفاصيل أكثر استخدم البحث أو محادثة AI."

def suggest_related_docs(doc_id: int, doc_text: str, all_doc_ids: list, db_get_doc) -> list:
    if not doc_text or not all_doc_ids:
        return []
    return []  # No cross-file relations per user note

def extract_subjects_from_text(text: str) -> list:
    if not text:
        return []
    system = "استخرج المواضيع من النص. رد بقائمة JSON فقط بدون markdown أو نص آخر. المواضيع بالعربية."
    prompt = f"""استخرج المواضيع الرئيسية من النص (2-7 مواضيع بالعربية).

النص:
{text[:2000]}

أعد قائمة JSON فقط: ["موضوع1", "موضوع2"]"""
    result, _ = _call_ai(prompt, system=system)
    try:
        match = re.search(r'\[[\s\S]*?\]', result or "")
        if match:
            arr = json.loads(match.group())
            return [str(x).strip()[:50] for x in arr if x and str(x).strip()][:7]
    except (json.JSONDecodeError, TypeError):
        pass
    return []


def suggest_topic_links(docs: list) -> tuple:
    """
    يقترح الربط بين وثائق متشابهة بالموضوع.
    docs: list of {id, subject, text_snippet}
    Returns: (list of {source_id, target_id, reason}, error_str or None)
    """
    if not docs or len(docs) < 2:
        return [], None
    docs = docs[:25]
    doc_ids = {d["id"] for d in docs}
    doc_list = "\n".join([
        f"وثيقة {d['id']}: {str(d.get('subject', ''))[:80]}"
        for d in docs
    ])
    system = "أنت محلل وثائق. رد بصيغة JSON فقط بدون أي نص إضافي. استخدم الأرقام المذكورة كما هي. حقل reason يجب أن يكون بالعربية."
    prompt = f"""الوثائق من اتحاد KOC (الأرقام = معرفات):
{doc_list}

أي وثائق تتشارك الموضوع؟ رد بصيغة JSON بهذا الشكل بالضبط. حقل reason يجب أن يكون بالعربية:
{{"pairs":[{{"a":1,"b":2,"reason":"الموضوع المشترك بالعربية"}}]}}

الأرقام المسموحة: {sorted(doc_ids)}
أعد 3-10 أزواج. إن لم يوجد تشابه: {{"pairs":[]}}"""
    result, err = _call_ai(prompt, system=system)
    if not result:
        return [], (err or "الذكاء الاصطناعي غير متاح. أضف مفتاح Gemini من الإعدادات.")
    raw = result.strip()
    # استخراج JSON (ربما داخل markdown)
    for pat in [r'```(?:json)?\s*([\s\S]*?)```', r'\{[\s\S]*\}', r'\[[\s\S]*\]']:
        m = re.search(pat, raw)
        if m:
            try:
                txt = m.group(1) if '```' in pat else m.group(0)
                data = json.loads(txt)
                pairs = []
                if isinstance(data, dict):
                    pairs = data.get("pairs") or data.get("links") or data.get("suggestions") or []
                elif isinstance(data, list):
                    pairs = data
                if not isinstance(pairs, list):
                    pairs = []
                out = []
                seen = set()
                for p in pairs:
                    a, b = None, None
                    if isinstance(p, dict):
                        a = p.get("a") or p.get("source_id") or p.get("doc1") or p.get("id1")
                        b = p.get("b") or p.get("target_id") or p.get("doc2") or p.get("id2")
                        reason = str(p.get("reason", p.get("subject", "")))[:200]
                    elif isinstance(p, (list, tuple)) and len(p) >= 2:
                        a, b = p[0], p[1]
                        reason = ""
                    else:
                        continue
                    try:
                        ai, bi = int(a), int(b)
                    except (TypeError, ValueError):
                        continue
                    if ai and bi and ai != bi and ai in doc_ids and bi in doc_ids:
                        key = (min(ai, bi), max(ai, bi))
                        if key not in seen:
                            seen.add(key)
                            out.append({
                                "source_id": key[0],
                                "target_id": key[1],
                                "reason": reason
                            })
                return out[:15], None
            except (json.JSONDecodeError, KeyError, TypeError, ValueError):
                continue
    return [], None
