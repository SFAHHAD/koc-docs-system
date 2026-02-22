"""Collection processing API router."""
import threading

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import Response

from config import PDF_FOLDER, SCANNED_ONLY, OCR_PREFER
from api_common import http_error, ErrorCode
from action_logger import log_action

router = APIRouter(prefix="/collection", tags=["Export"])

_collection_result = {"done": False, "result": None, "error": None}


@router.post("/process")
def process_collection():
    global _collection_result
    _collection_result = {"done": False, "result": None, "error": None}
    try:
        pdf_list = list(PDF_FOLDER.rglob("*.pdf"))
        initial_total = len(pdf_list)
    except Exception as e:
        return {"started": False, "total": 0, "error": str(e)[:100]}
    if SCANNED_ONLY and str(OCR_PREFER or "tesseract").lower() == "tesseract":
        from pdf_extractor import _is_tesseract_available
        if not _is_tesseract_available():
            return {"started": False, "total": 0, "error": "Tesseract not installed"}
    def run():
        try:
            from collection_processor import run_collection_full_process
            _collection_result["result"] = run_collection_full_process()
        except Exception as e:
            from logger import log
            log.exception("Collection failed")
            _collection_result["error"] = str(e)
        _collection_result["done"] = True
    log_action("collection_process", details="started")
    t = threading.Thread(target=run, daemon=True)
    t.start()
    return {"started": True, "total": initial_total}


@router.get("/progress")
def get_collection_progress():
    from collection_processor import get_progress
    p = get_progress()
    return {"running": p.get("running", False), "current": p.get("current", 0), "total": p.get("total", 0), "percent": p.get("percent", 0), "current_file": p.get("current_file", ""), "with_text": p.get("with_text", 0), "eta_seconds": p.get("eta_seconds", 0), "status": p.get("status", ""), "error": p.get("error"), "phase": p.get("phase", ""), "phase_label": p.get("phase_label", ""), "elapsed_seconds": p.get("elapsed_seconds", 0), "last_files": p.get("last_files", []), "extraction_hint": p.get("extraction_hint"), "run_summary": p.get("run_summary", "")}


@router.post("/cancel")
def cancel_collection():
    from collection_processor import request_collection_cancel
    request_collection_cancel()
    return {"ok": True}


@router.get("/result")
def get_collection_result():
    return _collection_result


@router.get("/export/text")
def export_collection_text(by_topic: bool = Query(True)):
    from collection_processor import export_unified_text
    try:
        text = export_unified_text(by_topic=by_topic)
        log_action("export_text", details="by_topic=%s" % by_topic)
        return Response(text, media_type="text/plain; charset=utf-8", headers={"Content-Disposition": "attachment; filename=KOC_documents.txt"})
    except Exception as e:
        http_error(ErrorCode.INTERNAL, str(e)[:150], 500)
