import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth import (
    check_password,
    clear_session_cookie,
    display_login,
    encrypted_login,
    end_all_sessions,
    end_session,
    find_user,
    guest_id_from_request,
    hash_password,
    make_guest_token,
    set_guest_cookie,
    set_session_cookie,
    start_session,
    user_from_request,
    uses_bearer,
    wants_token,
)
from app.cleanup import maybe_run_cleanup
from app.db import get_session
from app.login_limit import login_limiter
from app.models import User
from app.requests import read_credentials
from app.task_store import claim_guest_tasks

router = APIRouter()
DbSession = Annotated[Session, Depends(get_session)]


def _auth_response(
    db: Session,
    request: Request,
    user: User,
    guest_tasks_left: int,
    status_code: int = 200,
) -> JSONResponse:
    token = start_session(db, user)
    db.commit()
    payload: dict[str, object] = {"login": display_login(user)}
    if guest_tasks_left:
        payload["guest_tasks_left"] = guest_tasks_left
    if wants_token(request):
        payload["token"] = token
        return JSONResponse(payload, status_code=status_code)
    response = JSONResponse(payload, status_code=status_code)
    set_session_cookie(response, token)
    guest_id = guest_id_from_request(request)
    if guest_tasks_left and guest_id is not None:
        set_guest_cookie(response, guest_id)
    return response


@router.post("/auth/guest")
def guest_token(request: Request):
    guest_id = guest_id_from_request(request) if uses_bearer(request) else None
    return {"token": make_guest_token(guest_id or uuid.uuid4())}


@router.get("/auth/me")
def auth_me(request: Request, db: DbSession):
    user = user_from_request(request, db)
    if user is None:
        return JSONResponse({"login": None}, status_code=401)
    return {"login": display_login(user)}


@router.post("/auth/register")
async def register(request: Request, db: DbSession):
    login, password = await read_credentials(request)
    lookup, login_enc = encrypted_login(login)
    user = User(login=lookup, login_enc=login_enc, password_hash=hash_password(password), session_version=0)
    db.add(user)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Пользователь с таким логином уже существует.") from None
    left = claim_guest_tasks(db, request, user)
    maybe_run_cleanup(db)
    return _auth_response(db, request, user, left, status_code=201)


@router.post("/auth/login")
async def login(request: Request, db: DbSession):
    login_name, password = await read_credentials(request)
    retry_after = login_limiter.retry_after(login_name)
    if retry_after:
        raise HTTPException(
            status_code=429,
            detail="Слишком много попыток входа. Подождите немного и попробуйте снова.",
            headers={"Retry-After": str(retry_after)},
        )
    user = find_user(db, login_name)
    stored = user.password_hash if user is not None else None
    if not check_password(password, stored) or user is None:
        login_limiter.record_failure(login_name)
        raise HTTPException(status_code=401, detail="Неверный логин или пароль.")
    login_limiter.reset(login_name)
    left = claim_guest_tasks(db, request, user)
    maybe_run_cleanup(db)
    return _auth_response(db, request, user, left)


@router.post("/auth/logout")
def logout(request: Request, db: DbSession):
    end_session(request, db)
    db.commit()
    response = JSONResponse({"ok": True})
    clear_session_cookie(response)
    return response


@router.post("/auth/logout-all")
def logout_all(request: Request, db: DbSession):
    user = user_from_request(request, db)
    if user is None:
        raise HTTPException(status_code=401, detail="Войдите в аккаунт.")
    end_all_sessions(db, user)
    db.commit()
    response = JSONResponse({"ok": True})
    clear_session_cookie(response)
    return response
