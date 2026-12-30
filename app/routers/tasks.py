import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse, RedirectResponse
from sqlalchemy.orm import Session

from app.cleanup import maybe_run_cleanup
from app.crypto import encrypt_text
from app.db import get_session
from app.models import Task
from app.requests import read_title
from app.routers.pages import render_page
from app.security import wants_json
from app.task_store import (
    count_tasks,
    max_tasks_per_owner,
    owned_task,
    owner,
    remember_guest,
    task_payload,
    tasks_for,
)

router = APIRouter()
DbSession = Annotated[Session, Depends(get_session)]


def _done(request: Request, payload: dict | None = None, status_code: int = 200):
    if wants_json(request):
        return JSONResponse(payload if payload is not None else {"ok": True}, status_code=status_code)
    return RedirectResponse("/", status_code=303)


@router.get("/tasks")
def list_tasks(request: Request, db: DbSession):
    user, guest_id = owner(request, db)
    return [task.model_dump(mode="json") for task in tasks_for(db, user, guest_id)]


@router.post("/tasks")
async def create_task(request: Request, db: DbSession):
    title = await read_title(request)
    user, guest_id = owner(request, db)
    if user is None and guest_id is None:
        guest_id = uuid.uuid4()
    limit = max_tasks_per_owner()
    if count_tasks(db, user, guest_id) >= limit:
        raise HTTPException(status_code=409, detail=f"Достигнут лимит: не больше {limit} задач.")
    task = Task(
        title=encrypt_text(title),
        user_id=user.id if user else None,
        guest_id=None if user else guest_id,
    )
    db.add(task)
    db.commit()
    db.refresh(task)
    maybe_run_cleanup(db)
    response = _done(request, task_payload(task, title), status_code=201)
    if user is None:
        remember_guest(response, request, guest_id)
    return response


@router.post("/tasks/{task_id}/edit")
async def edit_task(task_id: uuid.UUID, request: Request, db: DbSession):
    try:
        title = await read_title(request)
    except HTTPException as exc:
        if wants_json(request):
            raise
        return render_page(request, db, error=str(exc.detail), status_code=exc.status_code)
    user, guest_id = owner(request, db)
    task = owned_task(db, task_id, user, guest_id)
    task.title = encrypt_text(title)
    db.commit()
    db.refresh(task)
    return _done(request, task_payload(task, title))


@router.post("/tasks/{task_id}/toggle")
def toggle_task(task_id: uuid.UUID, request: Request, db: DbSession):
    user, guest_id = owner(request, db)
    task = owned_task(db, task_id, user, guest_id)
    task.done = not task.done
    db.commit()
    db.refresh(task)
    return _done(request, task_payload(task))


@router.post("/tasks/{task_id}/delete")
def delete_task(task_id: uuid.UUID, request: Request, db: DbSession):
    user, guest_id = owner(request, db)
    task = owned_task(db, task_id, user, guest_id)
    db.delete(task)
    db.commit()
    return _done(request)
