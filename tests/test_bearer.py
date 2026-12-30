from fastapi.testclient import TestClient

TOKEN_MODE = {"X-Auth-Mode": "token"}
CROSS_SITE = {"Origin": "https://evil.example", "Sec-Fetch-Site": "cross-site"}


def _bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _register_token(client: TestClient, login: str, headers: dict[str, str] | None = None) -> str:
    response = client.post(
        "/auth/register",
        json={"login": login, "password": "secret-pass"},
        headers={**TOKEN_MODE, **(headers or {})},
    )
    assert response.status_code == 201
    body = response.json()
    assert body["login"] == login
    assert "session" not in response.cookies
    return body["token"]


def test_token_login_and_tasks_via_bearer(client: TestClient) -> None:
    token = _register_token(client, "native")
    assert client.get("/auth/me").status_code == 401
    assert client.get("/auth/me", headers=_bearer(token)).json() == {"login": "native"}

    created = client.post("/tasks", json={"title": "Из приложения"}, headers=_bearer(token))
    assert created.status_code == 201
    task_id = created.json()["id"]
    assert client.post(f"/tasks/{task_id}/toggle", headers=_bearer(token)).json()["done"] is True
    edited = client.post(f"/tasks/{task_id}/edit", json={"title": "Новое"}, headers=_bearer(token))
    assert edited.json()["title"] == "Новое"
    assert [task["title"] for task in client.get("/tasks", headers=_bearer(token)).json()] == ["Новое"]
    assert client.post(f"/tasks/{task_id}/delete", headers=_bearer(token)).json() == {"ok": True}
    assert client.get("/tasks", headers=_bearer(token)).json() == []

    logged = client.post("/auth/login", json={"login": "native", "password": "secret-pass"}, headers=TOKEN_MODE)
    assert logged.status_code == 200
    assert logged.json()["token"] != token


def test_web_login_does_not_expose_token(client: TestClient) -> None:
    response = client.post("/auth/register", json={"login": "browser", "password": "secret-pass"})
    assert "token" not in response.json()
    assert "session" in response.cookies


def test_bearer_skips_origin_check_but_cookies_do_not(client: TestClient) -> None:
    token = _register_token(client, "crossy")
    allowed = client.post("/tasks", json={"title": "Можно"}, headers={**_bearer(token), **CROSS_SITE})
    assert allowed.status_code == 201
    client.post("/auth/register", json={"login": "cookie_user", "password": "secret-pass"})
    blocked = client.post("/tasks", json={"title": "Нельзя"}, headers={"Accept": "application/json", **CROSS_SITE})
    assert blocked.status_code == 403


def test_bearer_ignores_cookies_and_rejects_bad_tokens(client: TestClient) -> None:
    client.post("/auth/register", json={"login": "cookie_owner", "password": "secret-pass"})
    assert client.get("/auth/me").status_code == 200
    assert client.get("/auth/me", headers=_bearer("forged.token")).status_code == 401
    assert client.get("/tasks", headers=_bearer("forged.token")).status_code == 401
    rejected = client.post("/tasks", json={"title": "x"}, headers={**_bearer("forged.token"), **CROSS_SITE})
    assert rejected.status_code == 401


def test_guest_token_flow_and_claim_on_register(client: TestClient) -> None:
    guest = client.post("/auth/guest").json()["token"]
    created = client.post("/tasks", json={"title": "Гостевая"}, headers=_bearer(guest))
    assert created.status_code == 201
    assert "guest" not in created.cookies
    assert [task["title"] for task in client.get("/tasks", headers=_bearer(guest)).json()] == ["Гостевая"]
    renewed = client.post("/auth/guest", headers=_bearer(guest)).json()["token"]
    assert [task["title"] for task in client.get("/tasks", headers=_bearer(renewed)).json()] == ["Гостевая"]

    token = _register_token(client, "claimer", _bearer(guest))
    assert [task["title"] for task in client.get("/tasks", headers=_bearer(token)).json()] == ["Гостевая"]
    assert client.get("/tasks", headers=_bearer(guest)).json() == []


def test_logout_and_logout_all_revoke_tokens(client: TestClient) -> None:
    first = _register_token(client, "revoker")
    second = client.post(
        "/auth/login", json={"login": "revoker", "password": "secret-pass"}, headers=TOKEN_MODE
    ).json()["token"]
    third = client.post("/auth/login", json={"login": "revoker", "password": "secret-pass"}, headers=TOKEN_MODE).json()[
        "token"
    ]

    assert client.post("/auth/logout", headers=_bearer(first)).status_code == 200
    assert client.get("/auth/me", headers=_bearer(first)).status_code == 401
    assert client.get("/auth/me", headers=_bearer(second)).status_code == 200

    assert client.post("/auth/logout-all", headers=_bearer(second)).status_code == 200
    assert client.get("/auth/me", headers=_bearer(second)).status_code == 401
    assert client.get("/auth/me", headers=_bearer(third)).status_code == 401


def test_cookie_and_bearer_share_one_account(client: TestClient) -> None:
    client.post("/auth/register", json={"login": "shared", "password": "secret-pass"})
    cookie_task = client.post("/tasks", json={"title": "Из браузера"}, headers={"Accept": "application/json"})
    assert cookie_task.status_code == 201

    token = client.post("/auth/login", json={"login": "shared", "password": "secret-pass"}, headers=TOKEN_MODE).json()[
        "token"
    ]
    titles = {task["title"] for task in client.get("/tasks", headers=_bearer(token)).json()}
    assert "Из браузера" in titles

    bearer_task = client.post("/tasks", json={"title": "Из приложения"}, headers=_bearer(token))
    assert bearer_task.status_code == 201
    browser_titles = {task["title"] for task in client.get("/tasks", headers={"Accept": "application/json"}).json()}
    assert "Из приложения" in browser_titles


def test_login_limit_applies_to_token_mode(client: TestClient, monkeypatch) -> None:
    monkeypatch.setenv("LOGIN_RATE_LIMIT", "2")
    monkeypatch.setenv("LOGIN_RATE_LIMIT_WINDOW", "300")
    client.post("/auth/register", json={"login": "limited", "password": "secret-pass"}, headers=TOKEN_MODE)
    for _ in range(2):
        failed = client.post(
            "/auth/login",
            json={"login": "limited", "password": "wrong-pass"},
            headers=TOKEN_MODE,
        )
        assert failed.status_code == 401
    blocked = client.post(
        "/auth/login",
        json={"login": "limited", "password": "secret-pass"},
        headers=TOKEN_MODE,
    )
    assert blocked.status_code == 429
