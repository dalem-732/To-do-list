import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app.cleanup import run_cleanup
from app.crypto import validate_crypto_config
from app.db import init_db, session_scope
from app.routers import auth, pages, tasks
from app.routers.pages import render_page
from app.security import BodyLimitMiddleware, OriginCheckMiddleware, RateLimitMiddleware, security_headers, wants_json
from app.templating import STATIC_DIR, static_url

__all__ = ["app", "static_url"]


@asynccontextmanager
async def lifespan(_app: FastAPI):
    validate_crypto_config()
    init_db()
    with session_scope() as db:
        run_cleanup(db)
    yield


def docs_enabled() -> bool:
    return os.environ.get("APP_ENV", "").casefold() != "production"


_docs = docs_enabled()
app = FastAPI(
    title="Список задач",
    lifespan=lifespan,
    docs_url="/docs" if _docs else None,
    redoc_url="/redoc" if _docs else None,
    openapi_url="/openapi.json" if _docs else None,
)
app.add_middleware(BodyLimitMiddleware)
app.add_middleware(OriginCheckMiddleware)
app.add_middleware(RateLimitMiddleware)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
app.include_router(pages.router)
app.include_router(auth.router)
app.include_router(tasks.router)


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)
    security_headers(request, response)
    return response


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    if request.method == "POST" and request.url.path == "/tasks" and not wants_json(request):
        detail = exc.detail if isinstance(exc.detail, str) else "Не удалось сохранить задачу."
        with session_scope() as db:
            return render_page(request, db, error=detail, status_code=exc.status_code)
    return JSONResponse({"detail": exc.detail}, status_code=exc.status_code, headers=exc.headers)
