"""Links and subjects API router."""
from typing import Optional

from fastapi import APIRouter
from database import get_connection
from api_common import LinkCreate, SubjectCreate

links_router = APIRouter(prefix="/links", tags=["Links"])
subjects_router = APIRouter(prefix="/subjects", tags=["Links"])


@links_router.get("")
def list_links(document_id: Optional[int] = None):
    conn = get_connection()
    cur = conn.cursor()
    if document_id:
        cur.execute("SELECT l.*, s.filename as source_file, t.filename as target_file FROM document_links l JOIN documents s ON s.id = l.source_id JOIN documents t ON t.id = l.target_id WHERE l.source_id = ? OR l.target_id = ?", (document_id, document_id))
    else:
        cur.execute("SELECT l.*, s.filename as source_file, t.filename as target_file FROM document_links l JOIN documents s ON s.id = l.source_id JOIN documents t ON t.id = l.target_id")
    rows = cur.fetchall()
    conn.close()
    return [dict(r) for r in rows]


@links_router.post("")
def create_link(data: LinkCreate):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("INSERT INTO document_links (source_id, target_id, link_type, notes) VALUES (?, ?, ?, ?)", (data.source_id, data.target_id, data.link_type, data.notes))
    conn.commit()
    return {"id": cur.lastrowid, "ok": True}


@links_router.delete("/{link_id}")
def delete_link(link_id: int):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("DELETE FROM document_links WHERE id = ?", (link_id,))
    conn.commit()
    conn.close()
    return {"ok": True}


@subjects_router.get("")
def list_subjects():
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT s.id, s.name, s.parent_id, (SELECT COUNT(*) FROM document_subjects ds WHERE ds.subject_id = s.id) as doc_count FROM subjects s ORDER BY doc_count DESC, s.name")
    rows = cur.fetchall()
    conn.close()
    return [{"id": r[0], "name": r[1], "parent_id": r[2], "doc_count": r[3] or 0} for r in rows]


@subjects_router.post("")
def create_subject(data: SubjectCreate):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("INSERT INTO subjects (name, parent_id) VALUES (?, ?)", (data.name, data.parent_id))
    conn.commit()
    return {"id": cur.lastrowid, "ok": True}
