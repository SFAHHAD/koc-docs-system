"""Login with username and password. Session token in response."""
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel
from database import get_connection
from auth_utils import hash_password, verify_password, create_token, session_expires_at, is_expired

router = APIRouter(prefix="/auth", tags=["Auth"])


class LoginBody(BaseModel):
    username: str
    password: str


class ChangePasswordBody(BaseModel):
    current_password: str
    new_password: str


def get_user_by_token(token: str) -> dict | None:
    """Return user dict if token is valid and not expired (id, username, display_name, is_admin)."""
    if not token or not token.strip():
        return None
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute(
            "SELECT u.id, u.username, u.display_name, COALESCE(u.is_admin, 0) FROM users u JOIN sessions s ON s.user_id = u.id WHERE s.token = ?",
            (token.strip(),),
        )
        row = cur.fetchone()
        if not row:
            return None
        cur.execute("SELECT expires_at FROM sessions WHERE token = ?", (token.strip(),))
        exp = cur.fetchone()
        if exp and is_expired(exp[0]):
            cur.execute("DELETE FROM sessions WHERE token = ?", (token.strip(),))
            conn.commit()
            return None
        return {"id": row[0], "username": row[1], "display_name": row[2], "is_admin": bool(row[3])}
    finally:
        conn.close()


@router.post("/login")
def login(body: LoginBody):
    """تسجيل الدخول: اسم المستخدم وكلمة المرور. يُرجع token تضعه في رأس الطلبات."""
    username = (body.username or "").strip()
    password = body.password or ""
    if not username or not password:
        raise HTTPException(status_code=400, detail="اسم المستخدم وكلمة المرور مطلوبان")
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute("SELECT id, username, password_hash, salt FROM users WHERE username = ?", (username,))
        row = cur.fetchone()
        if not row:
            raise HTTPException(status_code=401, detail="اسم المستخدم أو كلمة المرور غير صحيحة")
        user_id, _, pwd_hash, salt = row
        if not verify_password(password, salt, pwd_hash):
            raise HTTPException(status_code=401, detail="اسم المستخدم أو كلمة المرور غير صحيحة")
        token = create_token()
        expires = session_expires_at(24 * 7)  # 7 days
        cur.execute("INSERT INTO sessions (user_id, token, expires_at) VALUES (?, ?, ?)", (user_id, token, expires))
        conn.commit()
        return {"ok": True, "token": token, "username": username}
    finally:
        conn.close()


@router.post("/logout")
def logout(request: Request):
    """إبطال الجلسة (اختياري — يحذف التوكن من السيرفر)."""
    auth = request.headers.get("Authorization") or ""
    token = auth.replace("Bearer ", "").strip()
    if token:
        conn = get_connection()
        try:
            cur = conn.cursor()
            cur.execute("DELETE FROM sessions WHERE token = ?", (token,))
            conn.commit()
        finally:
            conn.close()
    return {"ok": True}


@router.get("/me")
def me(request: Request):
    """التحقق من الجلسة وإرجاع المستخدم الحالي."""
    auth = request.headers.get("Authorization") or ""
    token = auth.replace("Bearer ", "").strip()
    user = get_user_by_token(token)
    if not user:
        raise HTTPException(status_code=401, detail="غير مصرح")
    return {
        "ok": True,
        "username": user["username"],
        "id": user["id"],
        "display_name": user.get("display_name") or user["username"],
        "is_admin": user.get("is_admin", False),
        "password_change_recommended": user.get("username") == "admin",
    }


class UpdateProfileBody(BaseModel):
    display_name: str | None = None


@router.patch("/profile")
def update_profile(request: Request, body: UpdateProfileBody):
    """تحديث الملف الشخصي (الاسم المعروض) للمستخدم الحالي."""
    auth = request.headers.get("Authorization") or ""
    token = auth.replace("Bearer ", "").strip()
    user = get_user_by_token(token)
    if not user:
        raise HTTPException(status_code=401, detail="غير مصرح")
    display_name = (body.display_name or "").strip() or None
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute("UPDATE users SET display_name = ? WHERE id = ?", (display_name, user["id"]))
        conn.commit()
        return {"ok": True, "display_name": display_name}
    finally:
        conn.close()


@router.post("/change-password")
def change_password(request: Request, body: ChangePasswordBody):
    """تغيير كلمة مرور المستخدم الحالي (يتطلب التوكن)."""
    auth = request.headers.get("Authorization") or ""
    token = auth.replace("Bearer ", "").strip()
    user = get_user_by_token(token)
    if not user:
        raise HTTPException(status_code=401, detail="غير مصرح")
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute("SELECT password_hash, salt FROM users WHERE id = ?", (user["id"],))
        row = cur.fetchone()
        if not row or not verify_password(body.current_password, row[1], row[0]):
            raise HTTPException(status_code=400, detail="كلمة المرور الحالية غير صحيحة")
        salt, pwd_hash = hash_password(body.new_password)
        cur.execute("UPDATE users SET password_hash = ?, salt = ? WHERE id = ?", (pwd_hash, salt, user["id"]))
        conn.commit()
        return {"ok": True}
    finally:
        conn.close()
