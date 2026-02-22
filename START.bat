@echo off
chcp 65001 >nul
title KOC Union Documents
cd /d "%~dp0"

echo.
echo  ========================================
echo   وثائق اتحاد KOC - KOC Union Documents
echo  ========================================
echo.
echo  جاري التشغيل... (Starting...)
echo.
echo  افتح المتصفح على: http://127.0.0.1:8765
echo  Open browser at: http://127.0.0.1:8765
echo.
echo  المعالجة التلقائية ستبدأ عند التشغيل
echo  Auto-processing runs on startup
echo.
echo  إغلاق: اضغط Ctrl+C
echo.
echo  ========================================
echo.

python -m uvicorn api:app --host 127.0.0.1 --port 8765

pause
