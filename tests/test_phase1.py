import asyncio
import importlib
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

from fastapi.testclient import TestClient

JSON = {"Accept": "application/json"}
ROOT = Path(__file__).resolve().parent.parent
CAPACITOR = ROOT / "capacitor"


def _titles(client: TestClient) -> list[str]:
    return [task["title"] for task in client.get("/tasks", headers=JSON).json()]


def _add(client: TestClient, title: str) -> None:
    assert client.post("/tasks", json={"title": title}, headers=JSON).status_code == 201


def test_android_backup_is_disabled_and_version_bumped() -> None:
    manifest = (CAPACITOR / "android/app/src/main/AndroidManifest.xml").read_text()
    assert 'android:allowBackup="false"' in manifest
    assert 'android:allowBackup="true"' not in manifest
    gradle = (CAPACITOR / "android/app/build.gradle").read_text()
    assert "versionCode 3" in gradle
    assert 'versionName "1.0.2"' in gradle


def test_offline_screen_is_native_and_styled() -> None:
    config = json.loads((CAPACITOR / "capacitor.config.json").read_text())
    assert "errorPath" not in config["server"]
    assert config["server"]["url"] == "https://todo-api.dalemdev.xyz"
    assert not (CAPACITOR / "www/offline.html").exists()
    main = CAPACITOR / "android/app/src/main"
    layout = (main / "res/layout/offline_screen.xml").read_text()
    assert 'android:id="@+id/offline_retry"' in layout
    assert "Повторить" in layout
    assert 'android:background="#008080"' in layout
    assert 'android:background="#00007F"' in layout
    assert (main / "res/font/press_start_2p.ttf").is_file()
    activity = (main / "java/xyz/dalemdev/todolist/MainActivity.java").read_text()
    assert "bridge.setWebViewClient(new OfflineAwareClient())" in activity
    assert "request.isForMainFrame()" in activity
    assert "registerDefaultNetworkCallback" in activity
    assert "webView.loadUrl(url)" in activity
    borders = (main / "java/xyz/dalemdev/todolist/Win95BorderDrawable.java").read_text()
    for color in ("0xFFC3C3C3", "0xFFDFDFDF", "0xFF808080", "0xFFDEDEDE"):
        assert color in borders


def test_body_limit_stops_on_disconnect() -> None:
    from app.security import BodyLimitMiddleware

    called = False

    async def inner(scope, receive, send) -> None:
        nonlocal called
        called = True

    messages = iter([{"type": "http.request", "body": b"{", "more_body": True}])

    async def receive():
        try:
            return next(messages)
        except StopIteration:
            return {"type": "http.disconnect"}

    async def send(message) -> None:
        return None

    scope = {"type": "http", "method": "POST", "path": "/tasks", "headers": []}

    async def run() -> None:
        await asyncio.wait_for(BodyLimitMiddleware(inner)(scope, receive, send), timeout=2)

    asyncio.run(run())
    assert not called


def test_body_limit_still_reads_chunked_body() -> None:
    from app.security import BodyLimitMiddleware

    received = b""

    async def inner(scope, receive, send) -> None:
        nonlocal received
        while True:
            message = await receive()
            received += message.get("body", b"")
            if not message.get("more_body", False):
                break

    messages = iter(
        [
            {"type": "http.request", "body": b'{"a":', "more_body": True},
            {"type": "websocket.receive", "body": b"ignored"},
            {"type": "http.request", "body": b"1}", "more_body": False},
        ]
    )

    async def receive():
        return next(messages)

    async def send(message) -> None:
        return None

    scope = {"type": "http", "method": "POST", "path": "/tasks", "headers": []}
    asyncio.run(BodyLimitMiddleware(inner)(scope, receive, send))
    assert received == b'{"a":1}'


def _reload_main():
    import app.main

    return importlib.reload(app.main)


def test_docs_are_available_outside_production(client: TestClient) -> None:
    assert client.get("/docs").status_code == 200
    assert client.get("/openapi.json").status_code == 200
    assert client.get("/redoc").status_code == 200


def test_docs_are_disabled_in_production(client: TestClient, monkeypatch, database_url) -> None:
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("SESSION_SECRET", "p" * 40)
    monkeypatch.setenv("DATA_KEY", "ab" * 32)
    module = _reload_main()
    try:
        with TestClient(module.app) as production:
            assert production.get("/docs").status_code == 404
            assert production.get("/redoc").status_code == 404
            assert production.get("/openapi.json").status_code == 404
            assert production.get("/health").status_code == 200
    finally:
        monkeypatch.setenv("APP_ENV", "test")
        _reload_main()


def test_guest_tasks_over_limit_stay_in_guest_session(client: TestClient, monkeypatch) -> None:
    from app.main import app

    monkeypatch.setenv("MAX_TASKS_PER_OWNER", "3")
    assert client.post("/auth/register", json={"login": "limit_user", "password": "secret-pass"}).status_code == 201
    for index in range(2):
        _add(client, f"Своя {index}")
    client.post("/auth/logout")
    client.get("/")
    for index in range(3):
        _add(client, f"Гость {index}")

    logged = client.post("/auth/login", json={"login": "limit_user", "password": "secret-pass"})
    assert logged.status_code == 200
    assert logged.json()["guest_tasks_left"] == 2
    assert _titles(client) == ["Своя 0", "Своя 1", "Гость 0"]

    client.post("/auth/logout")
    assert _titles(client) == ["Гость 1", "Гость 2"]

    again = client.post("/auth/login", json={"login": "limit_user", "password": "secret-pass"})
    assert again.json()["guest_tasks_left"] == 2
    client.post("/auth/logout")
    assert _titles(client) == ["Гость 1", "Гость 2"]

    with TestClient(app) as other:
        other.get("/")
        assert _titles(other) == []


def test_guest_tasks_within_limit_are_all_moved(client: TestClient, monkeypatch) -> None:
    monkeypatch.setenv("MAX_TASKS_PER_OWNER", "3")
    assert client.post("/auth/register", json={"login": "fits_user", "password": "secret-pass"}).status_code == 201
    client.post("/auth/logout")
    client.get("/")
    _add(client, "Гость")
    logged = client.post("/auth/login", json={"login": "fits_user", "password": "secret-pass"})
    assert logged.status_code == 200
    assert "guest_tasks_left" not in logged.json()
    assert _titles(client) == ["Гость"]
    client.post("/auth/logout")
    assert _titles(client) == []


def test_left_guest_tasks_can_be_moved_after_freeing_space(client: TestClient, monkeypatch) -> None:
    monkeypatch.setenv("MAX_TASKS_PER_OWNER", "2")
    assert client.post("/auth/register", json={"login": "later_user", "password": "secret-pass"}).status_code == 201
    own = client.post("/tasks", json={"title": "Своя"}, headers=JSON).json()["id"]
    _add(client, "Своя 2")
    client.post("/auth/logout")
    client.get("/")
    _add(client, "Гость")
    logged = client.post("/auth/login", json={"login": "later_user", "password": "secret-pass"})
    assert logged.json()["guest_tasks_left"] == 1
    assert client.post(f"/tasks/{own}/delete", headers=JSON).status_code == 200
    client.post("/auth/logout")
    again = client.post("/auth/login", json={"login": "later_user", "password": "secret-pass"})
    assert "guest_tasks_left" not in again.json()
    assert _titles(client) == ["Своя 2", "Гость"]


def test_left_guest_tasks_get_a_fresh_expiry(client: TestClient, monkeypatch) -> None:
    from sqlalchemy import select

    from app.cleanup import purge_expired_guest_tasks
    from app.crypto import decrypt_text
    from app.db import _Session
    from app.models import Task

    monkeypatch.setenv("MAX_TASKS_PER_OWNER", "1")
    assert client.post("/auth/register", json={"login": "expiry_user", "password": "secret-pass"}).status_code == 201
    _add(client, "Своя")
    client.post("/auth/logout")
    client.get("/")
    _add(client, "Старый гость")
    session = _Session()
    try:
        for task in session.scalars(select(Task)).all():
            if decrypt_text(task.title) == "Старый гость":
                task.created_at = datetime.now(UTC) - timedelta(days=13)
        session.commit()
    finally:
        session.close()

    logged = client.post("/auth/login", json={"login": "expiry_user", "password": "secret-pass"})
    assert logged.json()["guest_tasks_left"] == 1

    session = _Session()
    try:
        purge_expired_guest_tasks(session)
        session.commit()
        left = [decrypt_text(task.title) for task in session.scalars(select(Task).where(Task.user_id.is_(None))).all()]
    finally:
        session.close()
    assert left == ["Старый гость"]
    client.post("/auth/logout")
    assert _titles(client) == ["Старый гость"]


def test_register_respects_limit_for_guest_tasks(client: TestClient, monkeypatch) -> None:
    monkeypatch.setenv("MAX_TASKS_PER_OWNER", "1")
    client.get("/")
    _add(client, "Гость 1")
    blocked = client.post("/tasks", json={"title": "Гость 2"}, headers=JSON)
    assert blocked.status_code == 409
    registered = client.post("/auth/register", json={"login": "new_user", "password": "secret-pass"})
    assert registered.status_code == 201
    assert "guest_tasks_left" not in registered.json()
    assert _titles(client) == ["Гость 1"]


def test_frontend_shows_left_guest_tasks() -> None:
    script = "".join(p.read_text() for p in sorted((ROOT / "app/static").rglob("*.js")))
    assert "guest_tasks_left" in script
    assert script.count("guestTasksLeftMessage(result.data)") == 2
