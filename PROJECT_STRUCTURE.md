# KOC Union — هيكل المشروع

## البرمجة (Backend)
```
api.py              — واجهة FastAPI الرئيسية
config.py           — تحميل الإعدادات
config.yaml         — ملف الإعدادات
database.py         — قاعدة البيانات
action_logger.py    — تسجيل إجراءات المستخدم
collection_processor.py — معالجة المجموعة
pdf_extractor.py    — استخراج النص من PDF
ai_service.py       — خدمة الذكاء الاصطناعي
ml_service.py       — التجميع بالتعلم الآلي
auto_processor.py   — المعالجة التلقائية
logger.py           — السجلات العامة
```

## التصميم (Frontend)
```
frontend/
  index.html        — الصفحة الرئيسية
  assets/
    styles.css      — التنسيقات
    app.js          — المنطق
    images/
      logo.jpg      — شعار KOC Union
```

## البيانات
```
data/
  koc_docs.db       — قاعدة SQLite
  koc_docs.log      — سجل التطبيق
  koc_docs_backup_*.db — النسخ الاحتياطية
```
