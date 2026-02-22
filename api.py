"""KOC Docs System - FastAPI Backend (AI-automated)"""
import threading
from pathlib import Path
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request

from config import PDF_FOLDER, AUTO_IMPORT_ON_STARTUP
from database import init_db


def _run_auto_startup():
    if not AUTO_IMPORT_ON_STARTUP:
        return
    def run():
        try:
            from auto_processor import run_full_auto
            run_full_auto()
        except Exception as e:
            try:
                from logger import log
                log.warning("Auto startup failed: %s", str(e)[:150])
            except Exception:
                pass
    threading.Thread(target=run, daemon=True).start()


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    _run_auto_startup()
    yield
    # shutdown if needed


async def _auth_middleware(request: Request, call_next):
    """Require Authorization Bearer token for /api/* except login."""
    path = request.scope.get("path") or ""
    if path.startswith("/api/"):
        if path in ("/api/auth/login", "/api/auth/register") or path.startswith("/api/health"):
            return await call_next(request)
        auth = request.headers.get("Authorization") or ""
        token = auth.replace("Bearer ", "").strip()
        from routes.auth import get_user_by_token
        user = get_user_by_token(token)
        if not user:
            return JSONResponse(
                status_code=401,
                content={"ok": False, "code": "UNAUTHORIZED", "message": "يجب تسجيل الدخول"},
            )
        request.state.user = user
    return await call_next(request)


app = FastAPI(
    title="KOC Union Documents System",
    description="نظام إدارة الوثائق الذكي — استخراج، ربط، بحث، تصدير",
    version="1.0",
    openapi_tags=[
        {"name": "Documents", "description": "إدارة الوثائق والمراسلات"},
        {"name": "Links", "description": "الروابط والمواضيع"},
        {"name": "Export", "description": "التصدير والنسخ الاحتياطي"},
        {"name": "Health", "description": "الصحة والإعدادات"},
        {"name": "AI", "description": "المحادثة والاقتراحات والملخص"},
    ],
    lifespan=lifespan,
)
app.add_middleware(BaseHTTPMiddleware, dispatch=_auth_middleware)


@app.exception_handler(Exception)
def global_exception_handler(request, exc):
    """معالجة استثناءات غير متوقعة — لا يتدخل في HTTPException."""
    from fastapi import HTTPException as FastAPIHTTPException
    from fastapi.responses import JSONResponse
    if isinstance(exc, FastAPIHTTPException):
        raise exc
    try:
        from logger import log
        log.exception("Unhandled exception: %s", str(exc)[:200])
    except Exception:
        pass
    err_detail = str(exc)[:250] if exc else ""
    return JSONResponse(
        status_code=500,
        content={
            "ok": False,
            "code": "INTERNAL_ERROR",
            "message": "خطأ داخلي. راجع السجلات.",
            "detail": err_detail,
        },
    )


# --- Include routers ---
from routes.documents import router as documents_router
from routes.items import router as items_router
from routes.links import links_router, subjects_router
from routes.misc import router as misc_router
from routes.collection import router as collection_router
from routes.suggestions import router as suggestions_router
from routes.admin import router as admin_router
from routes.export_routes import router as export_router
from routes.chat import router as chat_router
from routes.ml import router as ml_router
from routes.auth import router as auth_router

API_PREFIX = "/api"
app.include_router(auth_router, prefix=API_PREFIX)
app.include_router(documents_router, prefix=API_PREFIX)
app.include_router(items_router, prefix=API_PREFIX)
app.include_router(links_router, prefix=API_PREFIX)
app.include_router(subjects_router, prefix=API_PREFIX)
app.include_router(misc_router, prefix=API_PREFIX)
app.include_router(collection_router, prefix=API_PREFIX)
app.include_router(suggestions_router, prefix=API_PREFIX)
app.include_router(admin_router, prefix=API_PREFIX)
app.include_router(export_router, prefix=API_PREFIX)
app.include_router(chat_router, prefix=API_PREFIX)
app.include_router(ml_router, prefix=API_PREFIX)


# --- Serve frontend ---
FRONTEND = Path(__file__).parent / "frontend"
if FRONTEND.exists():
    app.mount("/assets", StaticFiles(directory=FRONTEND / "assets"), name="assets")
    @app.get("/")
    def index():
        return FileResponse(FRONTEND / "index.html")
    @app.get("/manifest.json")
    def manifest():
        return FileResponse(FRONTEND / "manifest.json", media_type="application/json")
    @app.get("/sw.js")
    def service_worker():
        return FileResponse(FRONTEND / "sw.js", media_type="application/javascript")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8765)
