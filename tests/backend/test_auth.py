from tests.backend.conftest import auth, register


def test_register_login_me(client):
    token, user = register(client)
    assert user["username"] == "alice" and user["elo_human"] == 1500
    r = client.get("/api/v1/auth/me", headers=auth(token))
    assert r.status_code == 200 and r.json()["id"] == user["id"]
    creds = {"email": "alice@example.com", "password": "secret1"}
    r = client.post("/api/v1/auth/login", json=creds)
    assert r.status_code == 200 and r.json()["token"]


def test_duplicate_and_bad_credentials(client):
    register(client)
    r = client.post("/api/v1/auth/register",
                    json={"username": "alice", "email": "x@example.com", "password": "secret1"})
    assert r.status_code == 409
    r = client.post("/api/v1/auth/login", json={"email": "alice@example.com", "password": "nope00"})
    assert r.status_code == 401
    assert client.get("/api/v1/auth/me").status_code == 401
    assert client.get("/api/v1/auth/me", headers=auth("garbage")).status_code == 401


def test_healthz(client):
    assert client.get("/healthz").json() == {"status": "ok"}


def _token(user_id: str, age_h: float, ttl_h: float, **claims) -> str:
    import time

    import jwt

    from backend.config import get_settings

    now = time.time() - age_h * 3600
    return jwt.encode({"sub": user_id, "kind": "access", "iat": now, "exp": now + ttl_h * 3600,
                       **claims}, get_settings().secret_key, algorithm="HS256")


def _ttl_hours(token: str) -> float:
    import jwt

    c = jwt.decode(token, options={"verify_signature": False})
    return (c["exp"] - c["iat"]) / 3600


def test_refresh_renews_tokens_and_guests_last_longer(client):
    """#6: an active player never expires; a guest cannot sign in again, so lasts longer."""
    token, user = register(client)
    old = _token(user["id"], age_h=6 * 24, ttl_h=7 * 24)  # issued by an earlier version
    r = client.post("/api/v1/auth/refresh", headers=auth(old))
    assert r.status_code == 200 and r.json()["user"]["id"] == user["id"]
    assert _ttl_hours(r.json()["token"]) == _ttl_hours(token) == 7 * 24
    expired = _token(user["id"], age_h=8 * 24, ttl_h=7 * 24)
    assert client.post("/api/v1/auth/refresh", headers=auth(expired)).status_code == 401
    assert client.post("/api/v1/auth/refresh").status_code == 401

    g = client.post("/api/v1/auth/guest").json()
    assert _ttl_hours(g["token"]) == 365 * 24
    short = _token(g["user"]["id"], age_h=24, ttl_h=7 * 24)
    renewed = client.post("/api/v1/auth/refresh", headers=auth(short)).json()["token"]
    assert _ttl_hours(renewed) == 365 * 24


def test_guest_token_does_not_outlive_registration(client):
    g = client.post("/api/v1/auth/guest").json()
    stale = _token(g["user"]["id"], age_h=8 * 24, ttl_h=365 * 24, guest=True)
    assert client.get("/api/v1/auth/me", headers=auth(stale)).status_code == 200
    up = client.post("/api/v1/auth/upgrade", headers=auth(stale), json={
        "username": "bound", "email": "bound@example.com", "password": "secret1"}).json()
    assert _ttl_hours(up["token"]) == 7 * 24
    assert client.get("/api/v1/auth/me", headers=auth(g["token"])).status_code == 200
    assert client.get("/api/v1/auth/me", headers=auth(stale)).status_code == 401


def test_refreshing_leaves_sign_in_attempts_alone(client):
    token, _ = register(client)
    for _ in range(30):
        assert client.post("/api/v1/auth/refresh", headers=auth(token)).status_code == 200
    r = client.post("/api/v1/auth/login",
                    json={"email": "alice@example.com", "password": "secret1"})
    assert r.status_code == 200


def test_email_case_does_not_matter(client):
    """#10: the same address in another case is the same account."""
    r = client.post("/api/v1/auth/register", json={
        "username": "alice", "email": "Alice@Example.com", "password": "secret1"})
    assert r.status_code == 201 and r.json()["user"]["email"] == "alice@example.com"
    for email in ("alice@example.com", "ALICE@example.COM"):
        r = client.post("/api/v1/auth/login", json={"email": email, "password": "secret1"})
        assert r.status_code == 200, email
    r = client.post("/api/v1/auth/register", json={
        "username": "alice2", "email": "aLice@example.com", "password": "secret1"})
    assert r.status_code == 409
    guest = client.post("/api/v1/auth/guest").json()["token"]
    r = client.post("/api/v1/auth/upgrade", headers=auth(guest), json={
        "username": "alice3", "email": "ALICE@example.com", "password": "secret1"})
    assert r.status_code == 409


def test_accounts_stored_in_mixed_case_still_sign_in(client):
    from backend.db import session_factory
    from backend.models import User
    from backend.security import hash_password

    with session_factory()() as db:
        for name, email, password in (("old1", "Bob@example.com", "first1"),
                                      ("old2", "bob@example.com", "second2")):
            db.add(User(username=name, email=email, password_hash=hash_password(password)))
        db.commit()
    for email, password, name in (("bob@example.com", "first1", "old1"),
                                  ("BOB@example.com", "second2", "old2"),
                                  ("Bob@example.com", "first1", "old1")):
        r = client.post("/api/v1/auth/login", json={"email": email, "password": password})
        assert r.status_code == 200 and r.json()["user"]["username"] == name
    r = client.post("/api/v1/auth/register", json={
        "username": "bob3", "email": "BOB@example.com", "password": "secret1"})
    assert r.status_code == 409


def test_simultaneous_registration_is_a_conflict(client, monkeypatch):
    register(client)
    guest = client.post("/api/v1/auth/guest").json()["token"]
    # both requests looked before either saved
    monkeypatch.setattr("backend.routers.auth.name_or_email_taken", lambda *a, **k: False)
    monkeypatch.setattr("backend.routers.profile.name_or_email_taken", lambda *a, **k: False)
    body = {"username": "alice", "email": "alice@example.com", "password": "secret1"}
    assert client.post("/api/v1/auth/register", json=body).status_code == 409
    assert client.post("/api/v1/auth/upgrade", json=body, headers=auth(guest)).status_code == 409


def test_long_passwords(client):
    body = {"username": "long", "email": "long@example.com", "password": "密碼" * 20}  # 120 bytes
    assert client.post("/api/v1/auth/register", json=body).status_code == 201
    assert client.post("/api/v1/auth/login", json=body).status_code == 200
