import os
import uuid
from datetime import UTC, datetime, timedelta

from fastapi import HTTPException, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.auth import (
    guest_id_from_request,
    set_guest_cookie,
    user_from_request,
    uses_bearer,
    wants_token,
)
from app.crypto import decrypt_text
from app.models import Task, User
from app.schemas import TaskOut

DEFAULT_MAX_TASKS = 500


def max_tasks_per_owner() -> int:
    try:
        return max(1, int(os.environ.get("MAX_TASKS_PER_OWNER", DEFAULT_MAX_TASKS)))
    except ValueError:
        return DEFAULT_MAX_TASKS


def owner(request: Request, db: Session) -> tuple[User | None, uuid.UUID | None]:
    user = user_from_request(request, db)
    if user is not None:
        return user, None
    guest_id = guest_id_from_request(request)
    if guest_id is None and uses_bearer(request):
        raise HTTPException(status_code=401, detail="Токен недействителен.")
    return None, guest_id


def _owner_condition(user: User | None, guest_id: uuid.UUID | None):
    if user is not None:
        return Task.user_id == user.id
    if guest_id is not None:
        return (Task.guest_id == guest_id) & Task.user_id.is_(None)
    return None


def task_out(task: Task, title: str | None = None) -> TaskOut:
    return TaskOut(
        id=task.id,
        title=title if title is not None else decrypt_text(task.title),
        done=task.done,
        created_at=task.created_at,
    )


def task_payload(task: Task, title: str | None = None) -> dict:
    return task_out(task, title).model_dump(mode="json")


def tasks_for(db: Session, user: User | None, guest_id: uuid.UUID | None) -> list[TaskOut]:
    condition = _owner_condition(user, guest_id)
    if condition is None:
        return []
    rows = db.scalars(select(Task).where(condition).order_by(Task.created_at.asc(), Task.id.asc()))
    return [task_out(task) for task in rows]


def count_tasks(db: Session, user: User | None, guest_id: uuid.UUID | None) -> int:
    condition = _owner_condition(user, guest_id)
    if condition is None:
        return 0
    return db.scalar(select(func.count()).select_from(Task).where(condition)) or 0


def owned_task(db: Session, task_id: uuid.UUID, user: User | None, guest_id: uuid.UUID | None) -> Task:
    task = db.get(Task, task_id)
    if task is not None:
        if user is not None and task.user_id == user.id:
            return task
        if user is None and guest_id is not None and task.guest_id == guest_id and task.user_id is None:
            return task
    raise HTTPException(status_code=404, detail="Задача не найдена.")


def claim_guest_tasks(db: Session, request: Request, user: User) -> int:
    guest_id = guest_id_from_request(request)
    if guest_id is None:
        return 0
    guest_tasks = db.scalars(
        select(Task)
        .where(Task.guest_id == guest_id, Task.user_id.is_(None))
        .order_by(Task.created_at.asc(), Task.id.asc())
    ).all()
    free = max(0, max_tasks_per_owner() - count_tasks(db, user, None))
    for task in guest_tasks[:free]:
        task.user_id = user.id
        task.guest_id = None
    left = guest_tasks[free:]
    if left:
        kept_at = datetime.now(UTC)
        for offset, task in enumerate(left):
            task.created_at = kept_at + timedelta(microseconds=offset)
    return len(left)


def remember_guest(response, request: Request, guest_id: uuid.UUID | None) -> None:
    if wants_token(request):
        return
    if guest_id is not None and guest_id_from_request(request) is None:
        set_guest_cookie(response, guest_id)
