"""Auth helpers: password hashing and session tokens. No extra dependencies."""
import hashlib
import secrets
from datetime import datetime, timedelta

def hash_password(password: str) -> tuple:
    """Returns (salt, password_hash) to store in DB."""
    salt = secrets.token_hex(16)
    h = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 100000)
    return (salt, h.hex())

def verify_password(password: str, salt: str, stored_hash: str) -> bool:
    """Verify password against stored salt and hash."""
    h = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 100000)
    return h.hex() == stored_hash

def create_token() -> str:
    return secrets.token_urlsafe(32)

def session_expires_at(hours: int = 24 * 7) -> str:
    return (datetime.utcnow() + timedelta(hours=hours)).isoformat()

def is_expired(expires_at: str) -> bool:
    try:
        return datetime.utcnow() >= datetime.fromisoformat(expires_at.replace("Z", "+00:00"))
    except Exception:
        return True
