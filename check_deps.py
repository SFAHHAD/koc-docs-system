#!/usr/bin/env python3
"""
KOC Docs - Check dependencies and configuration.
"""
import sys
import io

# Fix Windows console encoding for Arabic
if sys.stdout.encoding and "cp" in sys.stdout.encoding.lower():
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

def main():
    ok = True
    print("=== فحص نظام KOC Union Documents ===\n")

    # Python
    v = sys.version_info
    if v.major >= 3 and v.minor >= 9:
        print(f"  Python: OK ({v.major}.{v.minor}.{v.micro})")
    else:
        print(f"  Python: يحتاج 3.9+ (الحالي: {v.major}.{v.minor})")
        ok = False

    # Config
    try:
        from config import PDF_FOLDER, OCR_PREFER, OCR_DPI, SCANNED_ONLY
        print(f"  Config: OK")
        print(f"  PDF folder: {PDF_FOLDER}")
        if PDF_FOLDER.exists():
            pdf_count = len(list(PDF_FOLDER.rglob("*.pdf")))
            print(f"  ملفات PDF: {pdf_count}")
        else:
            print(f"  PDF folder: المجلد غير موجود")
            ok = False
        print(f"  OCR prefer: {OCR_PREFER}, DPI: {OCR_DPI}, scanned_only: {SCANNED_ONLY}")
        if OCR_PREFER == "google_vision":
            from config import GOOGLE_VISION_API_KEY
            print(f"  Google Vision: {'مفتاح مضبوط' if GOOGLE_VISION_API_KEY else 'GOOGLE_VISION_API_KEY غير مضبوط'}")
    except Exception as e:
        print(f"  Config: خطأ - {e}")
        ok = False

    # Required packages
    req = ["fastapi", "uvicorn", "pdfplumber", "fitz", "pydantic", "yaml"]
    for pkg in req:
        try:
            if pkg == "fitz":
                __import__("fitz")
            elif pkg == "yaml":
                __import__("yaml")
            else:
                __import__(pkg)
            print(f"  {pkg}: OK")
        except ImportError:
            print(f"  {pkg}: غير مثبت")
            ok = False

    # OCR
    try:
        from pdf_extractor import _is_tesseract_available
        if _is_tesseract_available():
            print(f"  Tesseract: OK")
        else:
            print(f"  Tesseract: غير متاح (اختياري إذا ocr_prefer: easyocr)")
    except Exception as e:
        print(f"  Tesseract: {e}")

    try:
        import easyocr
        print(f"  EasyOCR: OK")
    except ImportError:
        print(f"  EasyOCR: غير مثبت (مطلوب إذا ocr_prefer: easyocr)")

    # Database
    try:
        from database import get_connection, init_db
        init_db()
        c = get_connection()
        cur = c.cursor()
        cur.execute("SELECT COUNT(*) FROM documents")
        n = cur.fetchone()[0]
        c.close()
        print(f"  Database: OK ({n} وثائق)")
    except Exception as e:
        print(f"  Database: خطأ - {e}")
        ok = False

    print()
    if ok:
        print("  النتيجة: جاهز للتشغيل")
    else:
        print("  النتيجة: أصلح الأخطاء أعلاه ثم أعد المحاولة")
    return 0 if ok else 1

if __name__ == "__main__":
    sys.exit(main())
