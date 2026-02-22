"""
KOC Docs System - Professional PDF Text Extraction
الملفات نسخ ضوئية — تتطلب OCR بدقة عالية.
طبقات: pdfplumber → PyMuPDF (للـ PDF العادي) | OCR مباشر (للنسخ الضوئية)
"""
import re
import subprocess
import sys
from pathlib import Path

def _get_ocr_config():
    try:
        from config import OCR_DPI, SCANNED_ONLY, OCR_PREFER, GOOGLE_VISION_API_KEY
        prefer = (OCR_PREFER or "tesseract").lower()
        api_key = (GOOGLE_VISION_API_KEY or "").strip()
        return int(OCR_DPI) if OCR_DPI else 300, bool(SCANNED_ONLY), prefer, api_key
    except Exception:
        return 300, True, "tesseract", ""


def _ocr_google_vision(pdf_path: Path) -> str:
    """
    استخراج نص بـ Google Cloud Vision API — دقة عالية جداً.
    يتطلب: GOOGLE_VISION_API_KEY في متغير البيئة.
    """
    text_parts = []
    dpi, _, _, api_key = _get_ocr_config()
    if not api_key:
        log.warning("Google Vision: اضبط GOOGLE_VISION_API_KEY في متغير البيئة")
        return ""
    doc = None
    try:
        import base64
        import json
        import urllib.request
        import urllib.error
        import fitz
        doc = fitz.open(pdf_path)
        for page in doc:
            pix = page.get_pixmap(dpi=min(dpi, 300))
            img_data = pix.tobytes("png")
            b64 = base64.b64encode(img_data).decode("utf-8")
            body = json.dumps({
                "requests": [{
                    "image": {"content": b64},
                    "features": [{"type": "DOCUMENT_TEXT_DETECTION"}]
                }]
            }).encode("utf-8")
            url = f"https://vision.googleapis.com/v1/images:annotate?key={api_key}"
            req = urllib.request.Request(url, data=body, method="POST", headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=60) as resp:
                data = json.loads(resp.read().decode())
            for r in data.get("responses", []):
                if "fullTextAnnotation" in r:
                    text_parts.append(r["fullTextAnnotation"].get("text", "").strip())
                elif "error" in r:
                    log.warning(f"Google Vision: {r['error']}")
        return "\n\n".join(t for t in text_parts if t)
    except urllib.error.HTTPError as e:
        err_body = ""
        try:
            err_body = e.read().decode()[:300]
        except Exception:
            pass
        log.warning(f"Google Vision HTTP {e.code}: {err_body}")
        if e.code == 403 and "billing" in err_body.lower():
            log.warning("Google Vision يتطلب تفعيل Billing. سيتم استخدام EasyOCR/Tesseract.")
        return ""
    except Exception as e:
        log.warning(f"Google Vision: {e}")
        return ""
    finally:
        if doc is not None:
            try:
                doc.close()
            except Exception:
                pass

__all__ = [
    "extract_pdf_content",
    "extract_doc_number",
    "extract_doc_number_from_content",
    "extract_date_from_text",
    "extract_metadata_from_text",
    "extract_referenced_doc_numbers",
    "split_into_correspondences",
]

try:
    from logger import log
except ImportError:
    import logging
    log = logging.getLogger("pdf_extractor")

def extract_metadata_from_text(text: str) -> dict:
    """
    استخراج الموضوع والتاريخ والتفاصيل من نص الوثيقة فقط.
    يستخدم أنماط عربية وإنجليزية - لا AI ولا مصادر خارجية.
    """
    text = (text or "").strip()
    subject, doc_date, details = "", "", ""

    subject_patterns = [
        r"(?:الموضوع|العنوان|الموضوع الرئيسي|الموضوع:)\s*[:\-]?\s*(.+?)(?:\n|$)",
        r"(?:المذكرة|المراسلة|الخطاب)\s+(?:بشأن|حول|رقم)\s*[:\-]?\s*(.+?)(?:\n|$)",
        r"(?:Subject|Title|Topic)\s*[:\-]\s*(.+?)(?:\n|$)",
        r"^(?:الموضوع|العنوان)\s*[:\-]?\s*(.+)$",
        r"^#\s*(.+)$",
    ]
    for pat in subject_patterns:
        m = re.search(pat, text[:1500], re.IGNORECASE | re.MULTILINE)
        if m:
            subject = m.group(1).strip()[:200]
            break

    date_patterns = [
        r"(?:التاريخ|Date|تاريخ)\s*[:\-]?\s*(\d{1,4}[-/\.]\d{1,2}[-/\.]\d{1,4})",
        r"(?:التاريخ|Date)\s*[:\-]?\s*(\d{1,2}[-/\.]\d{1,2}[-/\.]\d{4})",
        r"\b(\d{4})[-/\.](\d{1,2})[-/\.](\d{1,2})\b",
        r"\b(\d{1,2})[-/\.](\d{1,2})[-/\.](\d{4})\b",
    ]
    for pat in date_patterns:
        m = re.search(pat, text[:2500], re.IGNORECASE)
        if m:
            g = m.groups()
            if len(g) == 1:
                doc_date = _normalize_date(g[0])
            else:
                try:
                    if int(g[0]) > 31:
                        y, mo, d = int(g[0]), int(g[1]), int(g[2])
                    else:
                        d, mo, y = int(g[0]), int(g[1]), int(g[2])
                    if 1 <= mo <= 12 and 1 <= d <= 31 and 1900 <= y <= 2100:
                        doc_date = f"{y:04d}-{mo:02d}-{d:02d}"
                except (ValueError, IndexError):
                    pass
            if doc_date:
                break

    lines = [l.strip() for l in text.split("\n") if l.strip()]
    detail_lines = []
    skip_words = ["الموضوع", "العنوان", "التاريخ", "Subject", "Date", "رقم", "Number", "السيد", "السيدة", "المكرم", "تحية"]
    for line in lines[:15]:
        if any(line.startswith(w) for w in skip_words) and len(line) < 80:
            continue
        if len(line) > 20:
            detail_lines.append(line)
        if len(detail_lines) >= 3 or sum(len(l) for l in detail_lines) > 300:
            break
    details = " ".join(detail_lines)[:500] if detail_lines else " ".join(lines[:5])[:400]

    if not subject and lines:
        for line in lines[:5]:
            if len(line) > 15 and not re.match(r"^\d+[/\-]", line):
                subject = line[:150]
                break

    subject = _sanitize_subject(subject)
    details = (details or "").strip()[:500]
    if doc_date and not re.match(r"^\d{4}-\d{2}-\d{2}$", doc_date):
        doc_date = ""
    return {"subject": subject, "document_date": doc_date, "details": details}

def _sanitize_subject(s: str) -> str:
    """تنظيف الموضوع من النص غير المرغوب (ترويسات، أرقام صفحة، إلخ)."""
    if not s or not s.strip():
        return ""
    s = s.strip()[:200]
    s = re.sub(r"\s*(?:ص\.?\s*)?\d+\s*(?:/\s*\d+)?\s*$", "", s)
    s = re.sub(r"^(?:صفحة|page)\s*\d+", "", s, flags=re.IGNORECASE)
    s = re.sub(r"\s+", " ", s).strip()
    return s[:200] if len(s) > 3 else ""


def _normalize_arabic_extraction(text: str) -> str:
    """تنظيف النص العربي المستخرج لتحسين الجودة والدقة."""
    if not text or not text.strip():
        return text
    t = text.strip()
    t = re.sub(r"[ \t]+", " ", t)
    t = re.sub(r"\n{3,}", "\n\n", t)
    return t.strip()


def _normalize_date(s: str) -> str:
    if not s or not s.strip():
        return ""
    s = s.strip()
    try:
        parts = re.split(r"[-/\.\s]", s)
        parts = [p for p in parts if p.strip()]
        if len(parts) >= 3:
            a = int(parts[0].strip())
            b = int(parts[1].strip())
            c = int(parts[2].strip())
            if a > 31:
                y, mo, d = a, b, c
            else:
                d, mo, y = a, b, c
            if 1 <= mo <= 12 and 1 <= d <= 31 and 1900 <= y <= 2100:
                return f"{y:04d}-{mo:02d}-{d:02d}"
    except (ValueError, IndexError, TypeError):
        pass
    return ""


_easyocr_reader = None
_easyocr_install_attempted = False

def _ensure_easyocr_installed():
    """تثبيت EasyOCR تلقائياً إذا لم يكن مثبتاً"""
    global _easyocr_install_attempted
    if _easyocr_install_attempted:
        return False
    try:
        import easyocr
        return True
    except ImportError:
        pass
    _easyocr_install_attempted = True
    log.info("EasyOCR غير مثبت - جاري التثبيت التلقائي: pip install easyocr")
    try:
        subprocess.run(
            [sys.executable, "-m", "pip", "install", "easyocr"],
            check=True,
            capture_output=True,
            timeout=300,
        )
        log.info("تم تثبيت EasyOCR بنجاح")
        return True
    except Exception as e:
        log.warning(f"فشل التثبيت التلقائي لـ EasyOCR: {e}. نفّذ يدوياً: pip install easyocr")
        return False

def _is_tesseract_available() -> bool:
    """التحقق من أن Tesseract مثبت ومتاح."""
    try:
        import pytesseract
        pytesseract.get_tesseract_version()
        return True
    except Exception:
        return False


def prepare_ocr_for_collection() -> str:
    """
    تحضير OCR قبل المعالجة.
    يُرجع '' عند النجاح، أو رسالة خطأ عند الفشل.
    """
    _, scanned_only, prefer, api_key = _get_ocr_config()
    if not scanned_only:
        return ""
    if prefer == "google_vision":
        if not api_key:
            return "Google Vision يتطلب GOOGLE_VISION_API_KEY في متغير البيئة. أو غيّر ocr_prefer في config.yaml."
        return ""
    if prefer == "tesseract":
        if not _is_tesseract_available():
            return (
                "Tesseract غير مثبت أو غير متاح. "
                "ثبّته من: https://github.com/UB-Mannheim/tesseract/wiki (مع حزم ara و eng). "
                "أو غيّر في config.yaml إلى: ocr_prefer: easyocr"
            )
        return ""
    reader = _get_easyocr_reader()
    if reader is None:
        return "فشل تحميل EasyOCR. نفّذ: pip install easyocr ثم أعد تشغيل المعالجة."
    return ""


def _get_easyocr_reader():
    """Singleton EasyOCR reader - يُحمّل النماذج مرة واحدة فقط. يثبّت easyocr تلقائياً إن لم يكن موجوداً."""
    global _easyocr_reader
    if _easyocr_reader is None:
        if not _ensure_easyocr_installed():
            return None
        try:
            import easyocr
            log.info("تحميل EasyOCR (أول مرة قد تأخذ دقائق)...")
            _easyocr_reader = easyocr.Reader(["ar", "en"], gpu=False, verbose=False)
            log.info("تم تحميل EasyOCR")
        except Exception as e:
            log.warning(f"EasyOCR init failed: {e}")
    return _easyocr_reader

def _ocr_tesseract(pdf_path: Path) -> str:
    """استخراج نص بالـ OCR عبر Tesseract (يتطلب تثبيته). يبدأ في ثوانٍ."""
    text_parts = []
    dpi, *_ = _get_ocr_config()
    try:
        import fitz
        import pytesseract
        from PIL import Image
        doc = fitz.open(pdf_path)
        for page in doc:
            pix = page.get_pixmap(dpi=dpi)
            img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
            page_text = pytesseract.image_to_string(img, lang="ara+eng")
            if page_text and page_text.strip():
                text_parts.append(page_text.strip())
        doc.close()
        return "\n\n".join(text_parts) if text_parts else ""
    except Exception as ex:
        log.info(f"Tesseract OCR not available: {ex}")
        return ""


def _preprocess_for_ocr(img_array):
    """تحسين الصورة للـ OCR — تباين وحدّة أوضح للنصوص الباهتة في النسخ الضوئية."""
    try:
        import numpy as np
        from PIL import Image, ImageEnhance, ImageFilter
        if img_array is None:
            return img_array
        pil = Image.fromarray(np.asarray(img_array, dtype=np.uint8))
        enh = ImageEnhance.Contrast(pil)
        pil = enh.enhance(1.4)
        enh = ImageEnhance.Sharpness(pil)
        pil = enh.enhance(1.2)
        return np.array(pil)
    except Exception:
        return img_array

def _ocr_easyocr(pdf_path: Path) -> str:
    """
    استخراج نص بالـ EasyOCR — دقة عالية للنسخ الضوئية.
    يُستخدم قارئ مُخزَّن لتجنب إعادة التحميل لكل ملف.
    """
    text_parts = []
    dpi, *_ = _get_ocr_config()
    try:
        import fitz
        import io
        from PIL import Image
        import numpy as np
        reader = _get_easyocr_reader()
        if not reader:
            return ""
        doc = fitz.open(pdf_path)
        for page in doc:
            pix = page.get_pixmap(dpi=dpi)
            img_data = pix.tobytes("png")
            img = Image.open(io.BytesIO(img_data)).convert("RGB")
            arr = np.array(img)
            arr = _preprocess_for_ocr(arr)
            result = reader.readtext(arr, paragraph=True, detail=0)
            page_text = " ".join(result).strip() if result else ""
            if page_text:
                text_parts.append(page_text)
        doc.close()
        return "\n\n".join(text_parts) if text_parts else ""
    except ImportError:
        if _ensure_easyocr_installed():
            return _ocr_easyocr(pdf_path)  # إعادة المحاولة بعد التثبيت
        log.info("EasyOCR غير مثبت - نفّذ: pip install easyocr")
        return ""
    except Exception as ex:
        log.warning(f"EasyOCR: {ex}")
        return ""


def extract_pdf_content(pdf_path: Path) -> dict:
    """
    استخراج نص وجداول من PDF.
    للنسخ الضوئية (scanned_only): OCR مباشرة بدقة عالية.
    للـ PDF العادي: pdfplumber → PyMuPDF → OCR.
    """
    result = {"text": "", "tables": [], "extraction_method": None}
    _, scanned_only, *_ = _get_ocr_config()

    # دائماً نجرب PyMuPDF أولاً (سريع) — عدة أوضاع لتحسين الاستخراج
    try:
        import fitz
        doc = fitz.open(pdf_path)
        texts = []
        for page in doc:
            t = page.get_text()
            page_text = (t or "").strip()
            # جرّب blocks للنصوص المعقدة (أحياناً أفضل من النص العادي)
            if not page_text or len(page_text) < 20:
                try:
                    d = page.get_text("dict")
                    blocks = d.get("blocks", []) if isinstance(d, dict) else []
                    parts = []
                    for b in blocks:
                        for ln in b.get("lines", []):
                            for sp in ln.get("spans", []):
                                pt = sp.get("text", "")
                                if pt:
                                    parts.append(pt)
                    block_text = " ".join(parts).strip()
                    if block_text and len(block_text) > len(page_text):
                        page_text = block_text
                except Exception:
                    pass
            if page_text:
                texts.append(page_text)
        doc.close()
        result["text"] = "\n\n".join(texts).strip()
        if result["text"] and len(result["text"]) > 15:
            result["extraction_method"] = "pymupdf"
    except Exception as e:
        result["error"] = str(e)

    if not scanned_only and (not result["text"] or len(result["text"]) < 25):
        try:
            import pdfplumber
            with pdfplumber.open(pdf_path) as pdf:
                for page in pdf.pages:
                    text = page.extract_text()
                    if text:
                        result["text"] += text + "\n\n"
                    for table in page.extract_tables() or []:
                        if table and any(any(cell for cell in row) for row in table):
                            result["tables"].append(table)
                result["text"] = result["text"].strip()
                if result["text"] and len(result["text"]) > 20:
                    result["extraction_method"] = "pdfplumber"
        except Exception as e2:
            result["error"] = result.get("error", "") + f"; pdfplumber: {e2}"

    # الطبقة OCR: عند فشل الاستخراج العادي أو scanned_only والنص قليل
    text = (result.get("text") or "").strip()
    min_ocr_len = 10  # نقبل نص OCR من 10 أحرف فما فوق
    if scanned_only or len(text) < 25:
        mode = "نسخ ضوئية" if scanned_only else f"نص={len(text)}"
        log.info(f"PDF {mode}: {pdf_path.name} - تشغيل OCR")
        _, __, prefer, *_ = _get_ocr_config()
        best_ocr = ""
        if prefer == "google_vision":
            ocr_text = _ocr_google_vision(pdf_path)
            if ocr_text and len(ocr_text.strip()) >= min_ocr_len:
                best_ocr = ocr_text.strip()
                result["extraction_method"] = "ocr_google_vision"
            if not best_ocr or len(best_ocr) < 50:
                ocr2 = _ocr_easyocr(pdf_path)
                if ocr2 and len(ocr2.strip()) > len(best_ocr):
                    best_ocr = ocr2.strip()
                    result["extraction_method"] = "ocr_easyocr"
            if not best_ocr or len(best_ocr) < 50:
                ocr3 = _ocr_tesseract(pdf_path)
                if ocr3 and len(ocr3.strip()) > len(best_ocr):
                    best_ocr = ocr3.strip()
                    result["extraction_method"] = "ocr_tesseract"
        elif prefer == "tesseract":
            ocr_text = _ocr_tesseract(pdf_path)
            if ocr_text and len(ocr_text.strip()) >= min_ocr_len:
                best_ocr = ocr_text.strip()
                result["extraction_method"] = "ocr_tesseract"
            if not best_ocr or len(best_ocr) < 50:
                ocr2 = _ocr_easyocr(pdf_path)
                if ocr2 and len(ocr2.strip()) > len(best_ocr):
                    best_ocr = ocr2.strip()
                    result["extraction_method"] = "ocr_easyocr"
        else:
            ocr_text = _ocr_easyocr(pdf_path)
            if ocr_text and len(ocr_text.strip()) >= min_ocr_len:
                best_ocr = ocr_text.strip()
                result["extraction_method"] = "ocr_easyocr"
            if not best_ocr or len(best_ocr) < 50:
                ocr2 = _ocr_tesseract(pdf_path)
                if ocr2 and len(ocr2.strip()) > len(best_ocr):
                    best_ocr = ocr2.strip()
                    result["extraction_method"] = "ocr_tesseract"
        if best_ocr:
            result["text"] = best_ocr
            log.info(f"OCR: {len(best_ocr)} حرف من {pdf_path.name}")

    if result.get("text"):
        result["text"] = _normalize_arabic_extraction(result["text"])
        meta = extract_metadata_from_text(result["text"])
        result["subject"] = meta["subject"]
        result["document_date"] = meta["document_date"]
        result["details"] = meta["details"]

    return result


def extract_date_from_text(text: str) -> str:
    """استخراج تاريخ (YYYY-MM-DD) من نص الوثيقة."""
    if not text:
        return ""
    m = re.search(r"(\d{4})[-/](\d{1,2})[-/](\d{1,2})", text[:2500])
    if m:
        return _normalize_date(m.group(0)) or ""
    m = re.search(r"(\d{1,2})[-/](\d{1,2})[-/](\d{4})", text[:2500])
    if m:
        return _normalize_date(m.group(0)) or ""
    return ""


def extract_doc_number_from_content(text: str) -> str:
    """
    استخراج رقم الوثيقة من المحتوى الداخلي (ليس اسم الملف).
    أمثلة: "رقم المذكرة: 23"، "الوثيقة رقم 45"، "Memo No. 12"
    """
    if not text or not text.strip():
        return ""
    t = text[:2000]
    patterns = [
        r"(?:رقم المذكرة|رقم الوثيقة|رقم المستند|رقم المراسلة)\s*[:\-]?\s*(\d+(?:[-\s]\d+)?)",
        r"(?:المذكرة|الوثيقة|المستند)\s+رقم\s+(\d+(?:[-\s]\d+)?)",
        r"(?:memo|document|ref)\s*(?:no\.?|#|:)\s*(\d+(?:[-\s]\d+)?)",
        r"^(?:رقم|الرقم)\s*[:\-]?\s*(\d{1,6})(?:\s|$|،|\.)",
    ]
    for pat in patterns:
        m = re.search(pat, t, re.IGNORECASE)
        if m:
            num = m.group(1).strip().replace(" ", "-")
            if num.replace("-", "").isdigit():
                return num
    return ""


def extract_referenced_doc_numbers(text: str, exclude_self: str = None) -> list:
    """
    استخراج أرقام الوثائق المُشار إليها من داخل النص.
    أمثلة: "المذكرة رقم 23"، "document 45"، "في إشارة إلى 67"، "رقم 12-2"
    يُستخدم للربط بناءً على المحتوى وليس اسم الملف.
    exclude_self: رقم الوثيقة الحالية — يُستبعد لتجنب الربط الذاتي.
    """
    if not text:
        return []
    found = set()
    text_clean = text[:8000]
    patterns = [
        r"(?:المذكرة|المذكر|المستند|وثيقة)\s+(?:رقم\s+)?(\d+(?:[-\s]\d+)?)",
        r"(?:في إشارة|إشارة) (?:إلى|لـ)?\s*(\d+(?:[-\s]\d+)?)",
        r"(?:document|memo|ref|doc)\s*(?:no\.?|#|:)?\s*(\d+(?:[-\s]\d+)?)",
        r"(?:رقم\s+المذكرة|رقم\s+الوثيقة)\s*[:\-]?\s*(\d+(?:[-\s]\d+)?)",
        r"(\d{1,5})\s*\.pdf",
    ]
    for pat in patterns:
        for m in re.finditer(pat, text_clean, re.IGNORECASE):
            num = m.group(1).strip().replace(" ", "-").replace("_", "-")
            if num and num.replace("-", "").replace(" ", "").isdigit():
                n = int(re.sub(r"\D", "", num)[:6] or "0")
                if 1 <= n <= 99999:
                    if exclude_self:
                        self_norm = str(exclude_self).strip().replace(" ", "-").replace("_", "-")
                        num_norm = num.replace(" ", "-").replace("_", "-")
                        if self_norm == num_norm:
                            continue
                    found.add(num)
    return sorted(found, key=lambda x: (len(x), x))


def split_into_correspondences(text: str) -> list:
    """
    فصل النص إلى مراسلات منفصلة داخل الملف الواحد.
    كل مراسلة لها: التاريخ، الموضوع، النوع، التفاصيل.
    يستخدم أنماط بداية المراسلات: التاريخ، الموضوع، المرجع، فواصل الصفحات.
    """
    if not text or not text.strip():
        return []
    text = text.strip()
    # أنماط بداية مراسلة جديدة (عربي/إنجليزي)
    split_patterns = [
        r"\n\s*(?:التاريخ|Date|تاريخ)\s*[:\-]\s*",  # بداية مراسلة بالتاريخ
        r"\n\s*(?:الموضوع|Subject|Topic)\s*[:\-]\s*",  # موضوع جديد
        r"\n\s*(?:المرجع|Reference|Ref)\s*[:\-]\s*",
        r"\n\s*(?:السيد|السيدة|Dear|Mr\.|Ms\.)\s+",  # خطاب رسمي
        r"\n\s*(?:المذكرة رقم|Memo No|Document)\s*",  # مذكرة جديدة
        r"\n-{3,}\n",  # فواصل
        r"\n\s*--\s*\d+\s+of\s+\d+\s*--\s*\n",  # صفحة X of Y
    ]
    chunks = [text]
    for pat in split_patterns:
        new_chunks = []
        for chunk in chunks:
            parts = re.split(pat, chunk, flags=re.IGNORECASE)
            for i, p in enumerate(parts):
                p = p.strip()
                if not p:
                    continue
                if len(p) > 40:
                    new_chunks.append(p)
                elif p and i > 0 and new_chunks and len(p) < 25:
                    # ألصق الأجزاء القصيرة جداً (مثل "2024-01-15") بالسابق
                    new_chunks[-1] = (new_chunks[-1] + "\n" + p).strip()
                elif p and len(p) > 15:
                    new_chunks.append(p)
        if len(new_chunks) > len(chunks):
            chunks = new_chunks
    items = []
    for i, chunk in enumerate(chunks):
        if len(chunk.strip()) < 30:
            continue
        chunk = _normalize_arabic_extraction(chunk)
        meta = extract_metadata_from_text(chunk)
        items.append({
            "extracted_text": chunk.strip(),
            "subject": meta.get("subject", ""),
            "document_date": meta.get("document_date", ""),
            "doc_type": "memo",
            "details": meta.get("details", ""),
        })
    if not items:
        meta = extract_metadata_from_text(text)
        items = [{
            "extracted_text": text[:10000],
            "subject": meta.get("subject", ""),
            "document_date": meta.get("document_date", ""),
            "doc_type": "memo",
            "details": meta.get("details", ""),
        }]
    return items


def extract_doc_number(filename: str) -> str:
    """استخراج رقم الوثيقة من اسم الملف (مثلاً 23.pdf → 23)."""
    name = Path(filename).stem
    return name.replace(" ", "-").replace("(", "").replace(")", "")
