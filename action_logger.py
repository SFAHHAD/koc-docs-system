"""KOC Docs - User Action Logging"""
from database import get_connection

def log_action(action: str, details: str = None, entity_type: str = None, entity_id: int = None):
    """Log user action for tracking."""
    try:
        conn = get_connection()
        cur = conn.cursor()
        cur.execute(
            "INSERT INTO action_log (action, details, entity_type, entity_id) VALUES (?, ?, ?, ?)",
            (action, details, entity_type, entity_id)
        )
        conn.commit()
        conn.close()
    except Exception:
        pass
