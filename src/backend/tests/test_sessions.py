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
