"""KOC Docs System - Configuration (fully offline)"""
import os
from pathlib import Path

# Project paths
BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(exist_ok=True)
DB_PATH = DATA_DIR / "koc_docs.db"


def _validate_pdf_folder(path: Path) -> Path:
    """التحقق من أن مجلد PDF آمن وموجود."""
    try:
        p = path.resolve()
        if not p.exists():
            p.mkdir(parents=True, exist_ok=True)
        return p
    except Exception:
        return path


def _load_yaml():
    try:
        import yaml
        p = BASE_DIR / "config.yaml"
        if p.exists():
            with open(p, encoding="utf-8") as f:
                return yaml.safe_load(f) or {}
    except Exception:
        pass
    return {}

_cfg = _load_yaml()
_pdf = _cfg.get("pdf_folder", "..")
_raw = (BASE_DIR / _pdf).resolve() if not os.path.isabs(str(_pdf)) else Path(_pdf)
PDF_FOLDER = _validate_pdf_folder(_raw)
KOC_ROOT = PDF_FOLDER
# Server
HOST = _cfg.get("host") or "127.0.0.1"
PORT = int(_cfg.get("port", 8765))

# AI — Gemini فقط. المفتاح من الواجهة أو GEMINI_API_KEY
AUTO_IMPORT_ON_STARTUP = _cfg.get("auto_import_on_startup", False)
AUTO_AI_ANALYSIS = _cfg.get("auto_ai_analysis", True)
AUTO_REFINE_TEXT = _cfg.get("auto_refine_text", True)  # معالجة النص المستخرج بالذكاء الاصطناعي لتحسين الصياغة
HTTP_PROXY = os.environ.get("HTTP_PROXY") or _cfg.get("http_proxy") or ""
HTTPS_PROXY = os.environ.get("HTTPS_PROXY") or _cfg.get("https_proxy") or ""

# OCR - للنسخ الضوئية. 300 أدق، 200 أسرع — الخيار في config
OCR_DPI = max(150, min(600, int(_cfg.get("ocr_dpi", 300))))
SCANNED_ONLY = _cfg.get("scanned_only", True)
OCR_PREFER = (_cfg.get("ocr_prefer") or "tesseract").lower()
if OCR_PREFER not in ("tesseract", "easyocr", "google_vision"):
    OCR_PREFER = "easyocr"
# Google Vision API: مفتاح من متغير البيئة GOOGLE_VISION_API_KEY أو GOOGLE_APPLICATION_CREDENTIALS
GOOGLE_VISION_API_KEY = (os.environ.get("GOOGLE_VISION_API_KEY") or "").strip()

# Gemini (محادثة AI): مفتاح من متغير البيئة أو من إعدادات المستخدم في الواجهة
GEMINI_API_KEY = (os.environ.get("GEMINI_API_KEY") or "").strip()


def validate_config() -> list:
    """التحقق من صحة الإعدادات وإرجاع قائمة التحذيرات."""
    warnings = []
    if not PDF_FOLDER.exists():
        warnings.append(f"مجلد PDF غير موجود: {PDF_FOLDER}")
    if PORT < 1 or PORT > 65535:
        warnings.append(f"منفذ غير صالح: {PORT}")
    return warnings