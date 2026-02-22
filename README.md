# وثائق اتحاد KOC - KOC Union Documents System

نظام إلكتروني ذكي لإدارة الوثائق. **معالجة تلقائية بالكامل** – يعمل بنفسه دون تدخل.

---

## الميزات الرئيسية

### معالجة تلقائية (AI)
- **استيراد تلقائي** عند بدء التشغيل
- **تحليل بالذكاء الاصطناعي**: الموضوع، الملخص، نوع الوثيقة (مذكرة/اجتماع/تقرير)
- **ربط من المحتوى** بين الوثائق (المراجع داخل النص، المواضيع، التسلسل كملاذ أخير)
- **مواضيع تلقائية** مستخرجة من المحتوى
- **استخراج التاريخ** من النص

### الواجهة
- **لوحة تحكم** مع إحصائيات وأحدث الوثائق
- **تبويبات**: لوحة التحكم | الوثائق | الجدول الزمني
- **بحث ذكي** مع تصفية حسب النوع والموضوع
- **وثائق مشابهة** واقتراحات ربط
- **تصدير CSV** ونسخة احتياطية من قاعدة البيانات
- **تبديل المظهر** (فاتح/داكن)
- **اختصار Esc** لإغلاق النوافذ

### إضافية
- **إعادة تحليل** وثيقة واحدة
- **رفع PDF** من الواجهة (إجراءات → رفع PDF)
- **عمليات جماعية**: تعديل الموضوع/النوع، حذف مؤقت
- **فلترة بالتاريخ** (من–إلى)
- **تمييز نتائج البحث** في الموضوع والتفاصيل
- **حذف مؤقت** و**سجل تدقيق** (audit_log)
- **Docker**: `docker-compose up`
- **ملف إعدادات** `config.yaml` للتخصيص

---

## التشغيل السريع

### 1. متطلبات
- Python 3.9+
- مفتاح **Gemini** (للذكاء الاصطناعي) من [Google AI Studio](https://aistudio.google.com)

### 2. تثبيت
```bash
cd koc-docs-system
pip install -r requirements.txt
python check_deps.py   # فحص التبعيات (اختياري)
```

**الملفات نسخ ضوئية:** ثبّت **Tesseract** (يُفضّل — يبدأ في ثوانٍ): [tesseract-ocr](https://github.com/UB-Mannheim/tesseract/wiki) مع حزم ara و eng. الافتراضي: `ocr_prefer: tesseract`.
أو **EasyOCR** (قد يأخذ ساعات للتثبيت الأول): `pip install easyocr` ثم في config: `ocr_prefer: easyocr`.

### 3. تشغيل النظام
- **Windows**: انقر مرتين على `START.bat`
- **أو**: `python -m uvicorn api:app --host 127.0.0.1 --port 8765`

### 4. المتصفح
افتح: **http://127.0.0.1:8765**

---

## الإعدادات (config.yaml)

```yaml
pdf_folder: "C:/path/to/documents"   # مجلد ملفات PDF
ocr_dpi: 300               # دقة OCR (300 أدق)
scanned_only: true         # true = نسخ ضوئية — OCR مباشرة
ocr_prefer: tesseract      # tesseract = أسرع | easyocr = بديل
# AI: Gemini فقط — أضف المفتاح من الواجهة (إجراءات → إعدادات) أو GEMINI_API_KEY
auto_import_on_startup: false
auto_ai_analysis: true
port: 8765
```

---

## الهيكل

```
KOC/
├── documents/            # ملفات PDF (أو المسار في config.pdf_folder)
│   └── *.pdf
└── koc-docs-system/
    ├── api.py
    ├── config.py
    ├── config.yaml
    ├── database.py
    ├── pdf_extractor.py
    ├── ai_service.py
    ├── auto_processor.py
    ├── logger.py
    ├── requirements.txt
    ├── START.bat
    ├── data/
    │   ├── koc_docs.db
    │   └── koc_docs.log
    └── frontend/
        ├── index.html
        └── assets/
            ├── styles.css
            └── app.js
```

---

## APIs

| المسار | الوصف |
|--------|--------|
| GET /api/documents | قائمة الوثائق (مع بحث) |
| GET /api/documents/{id} | تفاصيل وثيقة |
| GET /api/documents/{id}/pdf | فتح PDF |
| POST /api/documents/{id} | تحديث وثيقة |
| POST /api/documents/{id}/rescan | إعادة تحليل |
| GET /api/documents/{id}/similar | وثائق مشابهة |
| GET /api/stats | إحصائيات لوحة التحكم |
| GET /api/timeline | الجدول الزمني |
| POST /api/import | تشغيل المعالجة التلقائية |
| POST /api/collection/process | معالجة المجموعة (ربط من المحتوى) |
| GET /api/status | حالة AI وآخر معالجة |
| GET /api/health | فحص صحة الخادم |
| GET /api/export/documents | تصدير CSV |
| POST /api/backup | نسخة احتياطية |

---

## استكشاف الأخطاء

| المشكلة | الحل |
|---------|------|
| `cannot import extract_referenced_doc_numbers` | أعد تشغيل الخادم. التأكد من أن `pdf_extractor.py` يحتوي على الدالة. |
| لا يتم استخراج نص من PDF | الملفات ممسوحة ضوئياً. ثبّت Tesseract أو `easyocr`. |
| PDF غير موجود بعد النقل | تأكد أن `pdf_folder` في config يشير إلى مجلد documents الصحيح. |
| AI غير متاح | أضف مفتاح Gemini من الإعدادات (إجراءات → إعدادات) أو GEMINI_API_KEY |
| Port 8765 مستخدم | أوقف العملية: `netstat -ano` ابحث عن PID ثم `taskkill /PID &lt;id&gt;` |
