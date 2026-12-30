import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.auth import display_login, set_guest_cookie
from app.db import check_db, get_session
from app.task_store import owner, tasks_for
from app.templating import templates

router = APIRouter()
DbSession = Annotated[Session, Depends(get_session)]


def render_page(request: Request, db: Session, error: str | None = None, status_code: int = 200):
    user, guest_id = owner(request, db)
    response = templates.TemplateResponse(
        request,
        "index.html",
        {
            "tasks": tasks_for(db, user, guest_id),
            "error": error,
            "current_user": {"login": display_login(user)} if user else None,
        },
        status_code=status_code,
    )
    if user is None and guest_id is None:
        set_guest_cookie(response, uuid.uuid4())
    return response


@router.get("/health")
def health() -> JSONResponse:
    try:
        check_db()
    except (SQLAlchemyError, RuntimeError, OSError):
        return JSONResponse({"status": "error"}, status_code=503)
    return JSONResponse({"status": "ok"})


@router.get("/")
def index(request: Request, db: DbSession):
    return render_page(request, db)
