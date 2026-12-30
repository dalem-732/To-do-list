from pathlib import Path

from sqlalchemy import create_engine, inspect, text

ROOT = Path(__file__).resolve().parents[1]
JSON = {"Accept": "application/json"}


def _routes(app):
    found = set()
    stack = list(app.routes)
    while stack:
        route = stack.pop()
        original = getattr(route, "original_router", None)
        if original is not None:
            stack.extend(original.routes)
            continue
        path = getattr(route, "path", None)
        methods = getattr(route, "methods", None)
        if path and methods and not path.startswith("/static"):
            found.add((path, tuple(sorted(methods - {"HEAD"}))))
    return found


def test_routers_expose_same_paths() -> None:
    from app.main import app
    from app.routers import auth, pages, tasks

    assert _routes(app) == {
        ("/openapi.json", ("GET",)),
        ("/docs", ("GET",)),
        ("/docs/oauth2-redirect", ("GET",)),
        ("/redoc", ("GET",)),
        ("/health", ("GET",)),
        ("/", ("GET",)),
        ("/auth/me", ("GET",)),
        ("/auth/guest", ("POST",)),
        ("/auth/register", ("POST",)),
        ("/auth/login", ("POST",)),
        ("/auth/logout", ("POST",)),
        ("/auth/logout-all", ("POST",)),
        ("/tasks", ("GET",)),
        ("/tasks", ("POST",)),
        ("/tasks/{task_id}/edit", ("POST",)),
        ("/tasks/{task_id}/toggle", ("POST",)),
        ("/tasks/{task_id}/delete", ("POST",)),
    }
    assert {route.path for route in pages.router.routes} == {"/health", "/"}
    assert {route.path for route in auth.router.routes} == {
        "/auth/me",
        "/auth/guest",
        "/auth/register",
        "/auth/login",
        "/auth/logout",
        "/auth/logout-all",
    }
    assert {route.path for route in tasks.router.routes} == {
        "/tasks",
        "/tasks/{task_id}/edit",
        "/tasks/{task_id}/toggle",
        "/tasks/{task_id}/delete",
    }


def test_router_responses_keep_shape(client) -> None:
    created = client.post("/auth/register", json={"login": "phase3_user", "password": "secret-pass"}, headers=JSON)
    assert created.status_code == 201
    assert created.json() == {"login": "phase3_user"}
    me = client.get("/auth/me", headers=JSON)
    assert me.status_code == 200
    assert me.json() == {"login": "phase3_user"}
    task = client.post("/tasks", json={"title": "Задача"}, headers=JSON)
    assert task.status_code == 201
    body = task.json()
    assert set(body) == {"id", "title", "done", "created_at"}
    assert body["title"] == "Задача"
    listed = client.get("/tasks", headers=JSON)
    assert listed.status_code == 200
    assert listed.json() == [body]
    assert client.get("/health").json() == {"status": "ok"}
    page = client.get("/")
    assert page.status_code == 200
    assert 'type="module"' in page.text


def _index_columns(engine, name):
    for index in inspect(engine).get_indexes("tasks"):
        if index["name"] == name:
            return list(index["column_names"])
    return None


def test_composite_index_on_fresh_database(client, database_url) -> None:
    from app.db import normalize_database_url

    engine = create_engine(normalize_database_url(database_url))
    try:
        assert _index_columns(engine, "ix_tasks_user_id_created_at") == ["user_id", "created_at"]
        with engine.connect() as connection:
            versions = {row[0] for row in connection.execute(text("SELECT version FROM schema_migrations"))}
        assert "003_tasks_user_created_index" in versions
    finally:
        engine.dispose()


def test_composite_index_migration_on_existing_database(database_url) -> None:
    from app.db import init_db, normalize_database_url

    init_db(database_url)
    engine = create_engine(normalize_database_url(database_url))
    try:
        with engine.begin() as connection:
            connection.execute(text("DROP INDEX IF EXISTS ix_tasks_user_id_created_at"))
            connection.execute(text("DELETE FROM schema_migrations WHERE version = '003_tasks_user_created_index'"))
        assert _index_columns(engine, "ix_tasks_user_id_created_at") is None
        init_db(database_url)
        assert _index_columns(engine, "ix_tasks_user_id_created_at") == ["user_id", "created_at"]
        with engine.begin() as connection:
            connection.execute(text("DELETE FROM schema_migrations WHERE version = '003_tasks_user_created_index'"))
        init_db(database_url)
        assert _index_columns(engine, "ix_tasks_user_id_created_at") == ["user_id", "created_at"]
        init_db(database_url)
        with engine.connect() as connection:
            count = connection.execute(
                text("SELECT COUNT(*) FROM schema_migrations WHERE version = '003_tasks_user_created_index'")
            ).scalar()
        assert count == 1
    finally:
        engine.dispose()


def _register(client, login):
    response = client.post("/auth/register", json={"login": login, "password": "correct-pass"}, headers=JSON)
    assert response.status_code == 201
    client.post("/auth/logout", headers=JSON)


def test_login_limit_per_username(client, monkeypatch) -> None:
    monkeypatch.setenv("LOGIN_RATE_LIMIT", "3")
    _register(client, "limited_user")
    _register(client, "other_user")
    for _ in range(3):
        failed = client.post("/auth/login", json={"login": "limited_user", "password": "wrong-pass"}, headers=JSON)
        assert failed.status_code == 401
    blocked = client.post("/auth/login", json={"login": "Limited_User", "password": "correct-pass"}, headers=JSON)
    assert blocked.status_code == 429
    assert blocked.headers["retry-after"]
    assert blocked.json() == {"detail": "Слишком много попыток входа. Подождите немного и попробуйте снова."}
    other = client.post("/auth/login", json={"login": "other_user", "password": "correct-pass"}, headers=JSON)
    assert other.status_code == 200


def test_login_limit_counts_unknown_logins_and_resets_on_success(client, monkeypatch) -> None:
    monkeypatch.setenv("LOGIN_RATE_LIMIT", "2")
    for _ in range(2):
        assert (
            client.post("/auth/login", json={"login": "ghost_user", "password": "wrong-pass"}, headers=JSON).status_code
            == 401
        )
    assert (
        client.post("/auth/login", json={"login": "ghost_user", "password": "wrong-pass"}, headers=JSON).status_code
        == 429
    )
    _register(client, "reset_user")
    assert (
        client.post("/auth/login", json={"login": "reset_user", "password": "wrong-pass"}, headers=JSON).status_code
        == 401
    )
    assert (
        client.post("/auth/login", json={"login": "reset_user", "password": "correct-pass"}, headers=JSON).status_code
        == 200
    )
    client.post("/auth/logout", headers=JSON)
    assert (
        client.post("/auth/login", json={"login": "reset_user", "password": "wrong-pass"}, headers=JSON).status_code
        == 401
    )
    assert (
        client.post("/auth/login", json={"login": "reset_user", "password": "wrong-pass"}, headers=JSON).status_code
        == 401
    )
    assert (
        client.post("/auth/login", json={"login": "reset_user", "password": "correct-pass"}, headers=JSON).status_code
        == 429
    )


def test_login_limit_expires(client, monkeypatch) -> None:
    from app import login_limit

    monkeypatch.setenv("LOGIN_RATE_LIMIT", "1")
    monkeypatch.setenv("LOGIN_RATE_LIMIT_WINDOW", "30")
    clock = {"now": 1000.0}
    monkeypatch.setattr(login_limit.time, "monotonic", lambda: clock["now"])
    _register(client, "expire_user")
    assert (
        client.post("/auth/login", json={"login": "expire_user", "password": "wrong-pass"}, headers=JSON).status_code
        == 401
    )
    assert (
        client.post("/auth/login", json={"login": "expire_user", "password": "correct-pass"}, headers=JSON).status_code
        == 429
    )
    clock["now"] += 31
    assert (
        client.post("/auth/login", json={"login": "expire_user", "password": "correct-pass"}, headers=JSON).status_code
        == 200
    )


def test_frontend_is_split_into_modules() -> None:
    static = ROOT / "app/static"
    entry = (static / "app.js").read_text()
    for name in ("tasks", "windows", "account"):
        assert f'import "./js/{name}.js";' in entry
    assert 'from "./windows.js";' in (static / "js/taskbar.js").read_text()
    for name in ("tasks", "windows", "taskbar", "account", "errors"):
        assert (static / f"js/{name}.js").is_file()
    assert 'type="module"' in (ROOT / "app/templates/index.html").read_text()
