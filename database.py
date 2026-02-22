"""KOC Docs System - Database models and SQLite with FTS5 search"""
import sqlite3
from pathlib import Path
from datetime import datetime
from config import DB_PATH

def get_connection():
    conn = sqlite3.connect(DB_PATH, timeout=120)
    conn.row_factory = sqlite3.Row  # Dict-like rows
    conn.execute("PRAGMA busy_timeout=120000")  # 120 ثانية انتظار عند القفل
    conn.execute("PRAGMA journal_mode=WAL")  # التأكد من WAL لتقليل التعارض
    return conn

def init_db():
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("PRAGMA journal_mode=WAL")

    # Documents table
    cur.execute("""
        CREATE TABLE IF NOT EXISTS documents (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            filename TEXT UNIQUE NOT NULL,
            doc_number TEXT,
            doc_type TEXT,
            subject TEXT,
            details TEXT,
            date_added TEXT,
            document_date TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # Full-text search virtual table (maintained by app)
    cur.execute("""
        CREATE VIRTUAL TABLE IF NOT EXISTS documents_fts USING fts5(
            doc_id UNINDEXED,
            filename,
            doc_number,
            subject,
            details,
            content,
            tokenize='porter'
        )
    """)

    # Links between documents
    cur.execute("""
        CREATE TABLE IF NOT EXISTS document_links (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            source_id INTEGER,
            target_id INTEGER,
            link_type TEXT,
            notes TEXT,
            FOREIGN KEY (source_id) REFERENCES documents(id),
            FOREIGN KEY (target_id) REFERENCES documents(id)
        )
    """)

    # Subjects hierarchy (optional categorization)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS subjects (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            parent_id INTEGER,
            FOREIGN KEY (parent_id) REFERENCES subjects(id)
        )
    """)

    # Document-Subject mapping
    cur.execute("""
        CREATE TABLE IF NOT EXISTS document_subjects (
            document_id INTEGER,
            subject_id INTEGER,
            PRIMARY KEY (document_id, subject_id),
            FOREIGN KEY (document_id) REFERENCES documents(id),
            FOREIGN KEY (subject_id) REFERENCES subjects(id)
        )
    """)

    # Extracted content for search (raw text from PDF)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS document_content (
            document_id INTEGER PRIMARY KEY,
            extracted_text TEXT,
            tables_json TEXT,
            FOREIGN KEY (document_id) REFERENCES documents(id)
        )
    """)

    # مراسلات منفصلة داخل كل ملف (فصل حسب المحتوى)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS document_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            document_id INTEGER NOT NULL,
            item_index INTEGER NOT NULL,
            subject TEXT,
            doc_type TEXT,
            document_date TEXT,
            details TEXT,
            extracted_text TEXT,
            page_start INTEGER,
            page_end INTEGER,
            FOREIGN KEY (document_id) REFERENCES documents(id)
        )
    """)

    # FTS للمراسلات (بحث في المحتوى)
    cur.execute("""
        CREATE VIRTUAL TABLE IF NOT EXISTS document_items_fts USING fts5(
            item_id UNINDEXED,
            subject,
            details,
            content,
            tokenize='porter'
        )
    """)

    # Users (for login)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            salt TEXT NOT NULL,
            display_name TEXT,
            is_admin INTEGER NOT NULL DEFAULT 0,
            created_at TEXT DEFAULT (datetime('now'))
        )
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS sessions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            token TEXT UNIQUE NOT NULL,
            expires_at TEXT NOT NULL,
            created_at TEXT DEFAULT (datetime('now')),
            FOREIGN KEY (user_id) REFERENCES users(id)
        )
    """)
    try:
        cur.execute("CREATE INDEX IF NOT EXISTS idx_sessions_token ON sessions(token)")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_sessions_expires ON sessions(expires_at)")
    except sqlite3.OperationalError:
        pass
    # Add display_name, is_admin if missing (migration)
    for col, typ in [("display_name", "TEXT"), ("is_admin", "INTEGER NOT NULL DEFAULT 0")]:
        try:
            cur.execute(f"ALTER TABLE users ADD COLUMN {col} {typ}")
        except sqlite3.OperationalError:
            pass
    # Ensure default admin exists (username: admin, password: admin — غيّره بعد أول دخول)
    cur.execute("SELECT 1 FROM users WHERE username = ?", ("admin",))
    if not cur.fetchone():
        from auth_utils import hash_password
        salt, pwd_hash = hash_password("admin")
        cur.execute("INSERT INTO users (username, password_hash, salt, is_admin) VALUES (?, ?, ?, 1)", ("admin", pwd_hash, salt))
    else:
        cur.execute("UPDATE users SET is_admin = 1 WHERE username = ?", ("admin",))

    # Action log (user actions tracking)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS action_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            action TEXT NOT NULL,
            details TEXT,
            entity_type TEXT,
            entity_id INTEGER,
            created_at TEXT DEFAULT (datetime('now'))
        )
    """)
    try:
        cur.execute("CREATE INDEX IF NOT EXISTS idx_action_log_created ON action_log(created_at)")
    except sqlite3.OperationalError:
        pass

    # Processing log (last run, errors)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS processing_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            run_at TEXT,
            imported INTEGER,
            analyzed INTEGER,
            links_created INTEGER,
            status TEXT
        )
    """)

    # Add document_date if missing (for timeline)
    for col, typ in [
        ("document_date", "TEXT"),
        ("deleted_at", "TEXT"),
    ]:
        try:
            cur.execute(f"ALTER TABLE documents ADD COLUMN {col} {typ}")
        except sqlite3.OperationalError:
            pass

    # Audit log for document changes
    try:
        cur.execute("""
            CREATE TABLE IF NOT EXISTS audit_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                entity_type TEXT NOT NULL,
                entity_id INTEGER,
                action TEXT NOT NULL,
                old_values TEXT,
                new_values TEXT,
                created_at TEXT DEFAULT (datetime('now'))
            )
        """)
        cur.execute("CREATE INDEX IF NOT EXISTS idx_audit_entity ON audit_log(entity_type, entity_id)")
    except sqlite3.OperationalError:
        pass

    # Indexes for performance
    for idx, stmt in [
        ("idx_links_source", "CREATE INDEX IF NOT EXISTS idx_links_source ON document_links(source_id)"),
        ("idx_links_target", "CREATE INDEX IF NOT EXISTS idx_links_target ON document_links(target_id)"),
        ("idx_docs_filename", "CREATE INDEX IF NOT EXISTS idx_docs_filename ON documents(filename)"),
        ("idx_docs_docnum", "CREATE INDEX IF NOT EXISTS idx_docs_docnum ON documents(doc_number)"),
        ("idx_docs_type", "CREATE INDEX IF NOT EXISTS idx_docs_type ON documents(doc_type)"),
        ("idx_docsubj_doc", "CREATE INDEX IF NOT EXISTS idx_docsubj_doc ON document_subjects(document_id)"),
        ("idx_items_doc", "CREATE INDEX IF NOT EXISTS idx_items_doc ON document_items(document_id)"),
        ("idx_items_date", "CREATE INDEX IF NOT EXISTS idx_items_date ON document_items(document_date)"),
        ("idx_items_type", "CREATE INDEX IF NOT EXISTS idx_items_type ON document_items(doc_type)"),
        ("idx_docs_date", "CREATE INDEX IF NOT EXISTS idx_docs_date ON documents(document_date)"),
        ("idx_docs_subject", "CREATE INDEX IF NOT EXISTS idx_docs_subject ON documents(subject)"),
    ]:
        try:
            cur.execute(stmt)
        except sqlite3.OperationalError:
            pass

    conn.commit()
    conn.close()

if __name__ == "__main__":
    init_db()
    print("Database initialized at", DB_PATH)
