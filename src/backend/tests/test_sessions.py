"""Session lifecycle tests use a new in-memory database for every case."""

from datetime import datetime, timedelta

from db import SessionLocal
from models.user import User, utcnow


def issue(client, headers):
    response = client.post("/me/recovery-code", headers=headers)
    assert response.status_code == 201
    assert response.headers["cache-control"] == "no-store"
    return response.json()


def test_recovery_code_is_optional_and_private(client, make_user):
    uid, headers = make_user()
    assert client.post("/me/recovery-code").status_code == 401
    assert client.delete("/me/recovery-code").status_code == 401
    backup = issue(client, headers)
    assert datetime.fromisoformat(backup["expires_at"]) > utcnow() + timedelta(days=29)
    with SessionLocal() as db:
        user = db.get(User, uid)
        assert len(user.recovery_hash) == 64
        assert user.recovery_hash != backup["code"]
    assert backup["code"] not in client.get("/me", headers=headers).text
    assert client.delete("/me/recovery-code", headers=headers).status_code == 204
    with SessionLocal() as db:
        assert db.get(User, uid).recovery_hash is None
        assert db.get(User, uid).recovery_expires_at is None


def redeem(client, code):
    return client.post("/sessions/recover", json={"code": code})


def test_recovery_consumes_code_and_replaces_login(client, make_user):
    uid, original = make_user("A", ["music"])
    code = issue(client, original)["code"]
    response = redeem(client, code)
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert response.json()["id"] == uid
    assert redeem(client, code).status_code == 400
    assert client.get("/me", headers=original).status_code == 401
    current = {"Authorization": "Bearer " + response.json()["token"]}
    assert client.get("/me", headers=current).json()["interests"] == ["music"]


def test_expired_code_leaves_active_session_unchanged(client, make_user):
    uid, headers = make_user()
    code = issue(client, headers)["code"]
    with SessionLocal() as db:
        db.get(User, uid).recovery_expires_at = utcnow() - timedelta(seconds=1)
        db.commit()
    assert redeem(client, code).status_code == 400
    assert client.get("/me", headers=headers).status_code == 200
