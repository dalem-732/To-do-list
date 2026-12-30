from fastapi import HTTPException, Request
from pydantic import ValidationError

from app.auth import validate_login, validate_password
from app.schemas import TaskCreate


async def read_payload(request: Request, fields: tuple[str, ...], error: str) -> dict[str, str]:
    content_type = request.headers.get("content-type", "")
    if "application/json" in content_type:
        try:
            payload = await request.json()
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=error) from exc
        if not isinstance(payload, dict):
            raise HTTPException(status_code=422, detail=error)
    else:
        payload = await request.form()
    values = {name: payload.get(name, "") for name in fields}
    if not all(isinstance(value, str) for value in values.values()):
        raise HTTPException(status_code=422, detail=error)
    return values


async def read_credentials(request: Request) -> tuple[str, str]:
    values = await read_payload(request, ("login", "password"), "Введите логин и пароль.")
    try:
        return validate_login(values["login"]), validate_password(values["password"])
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


async def read_title(request: Request) -> str:
    values = await read_payload(request, ("title",), "Введите название задачи.")
    try:
        return TaskCreate(title=values["title"]).title
    except ValidationError as exc:
        message = exc.errors()[0]["msg"].removeprefix("Value error, ")
        raise HTTPException(status_code=422, detail=message) from exc
