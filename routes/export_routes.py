"""Export API: CSV, Word, Excel."""
import csv
import sqlite3
from io import StringIO
from typing import Optional

from fastapi import APIRouter, HTTPException
from fastapi.responses import Response

from database import get_connection
from action_logger import log_action
from api_common import http_error, ErrorCode

router = APIRouter(prefix="/export", tags=["Export"])

@router.get("/documents")
def export_documents_csv(search: Optional[str] = None, doc_type: Optional[str] = None):
    conn = get_connection()
    cur = conn.cursor()
    _del = "AND COALESCE(d.deleted_at,'') = ''"
    if search and search.strip():
        cur.execute("SELECT d.id, d.filename, d.doc_number, d.doc_type, d.subject, d.details, d.date_added FROM documents_fts f JOIN documents d ON d.id = f.doc_id WHERE documents_fts MATCH ? " + _del + " ORDER BY rank LIMIT 500", (search.strip(),))
    else:
        if doc_type:
            cur.execute("SELECT id, filename, doc_number, doc_type, subject, details, date_added FROM documents WHERE COALESCE(deleted_at,'') = '' AND doc_type = ? ORDER BY filename LIMIT 500", (doc_type,))
        else:
            cur.execute("SELECT id, filename, doc_number, doc_type, subject, details, date_added FROM documents WHERE COALESCE(deleted_at,'') = '' ORDER BY filename LIMIT 500")
    rows = cur.fetchall()
    conn.close()
    si = StringIO()
    w = csv.writer(si)
    w.writerow(["ID", "File", "Number", "Type", "Subject", "Details", "Date"])
    for r in rows:
        w.writerow([r[0], r[1], r[2], r[3], r[4], (r[5] or "")[:200], r[6] or ""])
    log_action("export_csv", details=search or "all")
    return Response(si.getvalue(), media_type="text/csv; charset=utf-8-sig", headers={"Content-Disposition": "attachment; filename=documents.csv"})

@router.get("/word")
def export_documents_word(search: Optional[str] = None, doc_type: Optional[str] = None):
    try:
        from docx import Document
        import io
    except ImportError:
        http_error(ErrorCode.INTERNAL, "pip install python-docx", 500)
    conn = get_connection()
    cur = conn.cursor()
    if search and search.strip():
        try:
            cur.execute("SELECT d.id, d.filename, d.doc_number, d.doc_type, d.subject, d.details, d.date_added FROM documents_fts f JOIN documents d ON d.id = f.doc_id WHERE documents_fts MATCH ? AND COALESCE(d.deleted_at,'') = '' ORDER BY rank LIMIT 500", (search.strip(),))
        except sqlite3.OperationalError:
            cur.execute("SELECT id, filename, doc_number, doc_type, subject, details, date_added FROM documents WHERE COALESCE(deleted_at,'') = '' AND (filename LIKE ? OR subject LIKE ?) LIMIT 500", (f"%{search}%", f"%{search}%"))
    else:
        if doc_type:
            cur.execute("SELECT id, filename, doc_number, doc_type, subject, details, date_added FROM documents WHERE COALESCE(deleted_at,'') = '' AND doc_type = ? ORDER BY filename LIMIT 500", (doc_type,))
        else:
            cur.execute("SELECT id, filename, doc_number, doc_type, subject, details, date_added FROM documents WHERE COALESCE(deleted_at,'') = '' ORDER BY filename LIMIT 500")
    rows = cur.fetchall()
    conn.close()
    doc = Document()
    doc.add_heading("KOC Documents", 0)
    for r in rows:
        p = doc.add_paragraph()
        p.add_run("#%s" % r[0]).bold = True
        p.add_run(" | %s | %s | %s\n" % (r[1], r[3] or "memo", r[6] or ""))
        p.add_run("Subject: %s\n" % (r[4] or "-"))
        p.add_run("Details: %s\n" % ((r[5] or "")[:500]))
    buf = io.BytesIO()
    doc.save(buf)
    buf.seek(0)
    log_action("export_word", details=search or "all")
    return Response(buf.getvalue(), media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document", headers={"Content-Disposition": "attachment; filename=documents.docx"})

@router.get("/excel")
def export_documents_excel(search: Optional[str] = None, doc_type: Optional[str] = None):
    try:
        from openpyxl import Workbook
        import io
    except ImportError:
        http_error(ErrorCode.INTERNAL, "pip install openpyxl", 500)
    conn = get_connection()
    cur = conn.cursor()
    if search and search.strip():
        try:
            cur.execute("SELECT d.id, d.filename, d.doc_number, d.doc_type, d.subject, d.details, d.date_added FROM documents_fts f JOIN documents d ON d.id = f.doc_id WHERE documents_fts MATCH ? AND COALESCE(d.deleted_at,'') = '' ORDER BY rank LIMIT 500", (search.strip(),))
        except sqlite3.OperationalError:
            cur.execute("SELECT id, filename, doc_number, doc_type, subject, details, date_added FROM documents WHERE COALESCE(deleted_at,'') = '' AND (filename LIKE ? OR subject LIKE ?) LIMIT 500", (f"%{search}%", f"%{search}%"))
    else:
        if doc_type:
            cur.execute("SELECT id, filename, doc_number, doc_type, subject, details, date_added FROM documents WHERE COALESCE(deleted_at,'') = '' AND doc_type = ? ORDER BY filename LIMIT 500", (doc_type,))
        else:
            cur.execute("SELECT id, filename, doc_number, doc_type, subject, details, date_added FROM documents WHERE COALESCE(deleted_at,'') = '' ORDER BY filename LIMIT 500")
    rows = cur.fetchall()
    conn.close()
    wb = Workbook()
    ws = wb.active
    ws.title = "Documents"
    ws.append(["ID", "File", "Number", "Type", "Subject", "Details", "Date"])
    for r in rows:
        ws.append([r[0], r[1], r[2], r[3], (r[4] or "")[:200], (r[5] or "")[:500], r[6] or ""])
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    log_action("export_excel", details=search or "all")
    return Response(buf.getvalue(), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", headers={"Content-Disposition": "attachment; filename=documents.xlsx"})
