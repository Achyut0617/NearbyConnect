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


def test_recovery_without_logout_clears_previous_device_data(client, make_user, sent_pushes):
    """A lost phone may still be sharing and registered for notifications."""
    uid, phone = make_user("A")
    _, sender = make_user("B")
    location = {"consent": True, "lat": 1.0, "lon": 2.0}
    assert client.put("/me/location", json=location, headers=phone).json()["fresh"]
    device = {"token": "ExpoPushToken[previousDevice]"}
    assert client.put("/me/push-token", json=device, headers=phone).json()["notifications"]
    code = issue(client, phone)["code"]

    recovered = redeem(client, code)
    assert recovered.status_code == 200
    current = {"Authorization": "Bearer " + recovered.json()["token"]}
    assert client.get("/me/location", headers=current).json() == {
        "sharing": False, "fresh": False, "updated_at": None,
    }
    with SessionLocal() as db:
        user = db.get(User, uid)
        assert user.last_lat is None and user.last_lon is None
        assert user.push_token is None

    request = client.post("/connect-requests", json={"to_user_id": uid}, headers=sender)
    assert request.status_code == 201
    assert sent_pushes == []
    inbox = client.get("/connect-requests", headers=current).json()["incoming"]
    assert [item["id"] for item in inbox] == [request.json()["id"]]


def test_expired_code_leaves_active_session_unchanged(client, make_user):
    uid, headers = make_user()
    code = issue(client, headers)["code"]
    with SessionLocal() as db:
        db.get(User, uid).recovery_expires_at = utcnow() - timedelta(seconds=1)
        db.commit()
    assert redeem(client, code).status_code == 400
    assert client.get("/me", headers=headers).status_code == 200


def test_logout_ends_sharing_and_push_but_preserves_recovery(client, make_user):
    uid, headers = make_user("A", ["ai"])
    backup = issue(client, headers)["code"]
    with SessionLocal() as db:
        user = db.get(User, uid)
        user.share_location = True
        user.last_lat, user.last_lon = 1.0, 2.0
        user.location_updated_at = utcnow()
        user.push_token = "test device"
        db.commit()
    assert client.delete("/me/session").status_code == 401
    assert client.delete("/me/session", headers=headers).status_code == 204
    assert client.get("/me", headers=headers).status_code == 401
    with SessionLocal() as db:
        user = db.get(User, uid)
        assert not user.share_location
        assert user.last_lat is user.last_lon is user.location_updated_at is user.push_token is None
    assert redeem(client, backup).json()["id"] == uid


def test_replacement_and_revocation_are_scoped_to_one_account(client, make_user):
    _, first = make_user("A")
    other_id, other = make_user("B")
    other_code = issue(client, other)["code"]
    old = issue(client, first)["code"]
    replacement = issue(client, first)["code"]
    assert redeem(client, old).status_code == 400
    assert client.delete("/me/recovery-code", headers=first).status_code == 204
    assert redeem(client, replacement).status_code == 400
    assert redeem(client, other_code).json()["id"] == other_id


def test_delayed_device_updates_cannot_restore_sharing_after_logout(client, make_user):
    import pytest
    from fastapi import HTTPException

    from auth import update_current_user

    uid, headers = make_user()
    with SessionLocal() as db:
        before_sign_out = db.get(User, uid)
        db.expunge(before_sign_out)
    assert client.delete("/me/session", headers=headers).status_code == 204
    with SessionLocal() as db:
        with pytest.raises(HTTPException) as error:
            update_current_user(db, before_sign_out, share_location=True, push_token="old")
        assert error.value.status_code == 401
        assert not db.get(User, uid).share_location
        assert db.get(User, uid).push_token is None


def test_stale_session_cannot_change_interests(client, make_user):
    import pytest
    from fastapi import HTTPException
    from routers.profile import InterestsBody, set_interests

    uid, headers = make_user(interests=["ai"])
    with SessionLocal() as db:
        stale = db.get(User, uid)
        db.expunge(stale)
    assert client.delete("/me/session", headers=headers).status_code == 204
    with SessionLocal() as db:
        with pytest.raises(HTTPException) as error:
            set_interests(InterestsBody(interests=["music"]), stale, db)
        assert error.value.status_code == 401
        assert db.get(User, uid).interests == ["ai"]
