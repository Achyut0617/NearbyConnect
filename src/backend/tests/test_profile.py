"""Tests for sign-up and interests (Step 5)."""

from sqlalchemy import select

from db import SessionLocal
from models.user import User


def test_signup_returns_id_and_token(client):
    r = client.post("/users", json={"display_name": "  Achyut  "})
    assert r.status_code == 201
    body = r.json()
    assert body["display_name"] == "Achyut"
    assert len(body["token"]) > 20


def test_signup_blank_name_rejected(client):
    assert client.post("/users", json={"display_name": "   "}).status_code == 422
    assert client.post("/users", json={}).status_code == 422


def test_token_is_stored_hashed_not_plain(client):
    token = client.post("/users", json={"display_name": "A"}).json()["token"]
    with SessionLocal() as db:
        user = db.scalar(select(User))
        assert user.token_hash != token
        assert len(user.token_hash) == 64


def test_post_then_get_returns_same_tags(client, make_user):
    # The Step 5 "Check" from PLAN.md.
    _, headers = make_user()
    r = client.put("/me/interests", json={"interests": ["AI", "startups"]}, headers=headers)
    assert r.status_code == 200
    r = client.get("/me/interests", headers=headers)
    assert r.json() == {"interests": ["ai", "startups"]}


def test_interests_are_cleaned(client, make_user):
    _, headers = make_user()
    r = client.put("/me/interests",
                   json={"interests": ["  AI ", "ai", "", "Machine   Learning", "   "]},
                   headers=headers)
    assert r.json()["interests"] == ["ai", "machine learning"]


def test_interests_replace_not_append(client, make_user):
    _, headers = make_user(interests=["ai"])
    client.put("/me/interests", json={"interests": ["music"]}, headers=headers)
    assert client.get("/me/interests", headers=headers).json()["interests"] == ["music"]


def test_too_many_or_too_long_interests_rejected(client, make_user):
    _, headers = make_user()
    many = [f"tag{i}" for i in range(21)]
    assert client.put("/me/interests", json={"interests": many}, headers=headers).status_code == 422
    assert client.put("/me/interests", json={"interests": ["x" * 41]}, headers=headers).status_code == 422


def test_requires_token(client):
    assert client.get("/me/interests").status_code == 401
    assert client.get("/me/interests", headers={"Authorization": "Bearer wrong"}).status_code == 401
    assert client.put("/me/interests", json={"interests": ["ai"]}).status_code == 401


def test_users_cannot_see_each_others_interests(client, make_user):
    _, alice = make_user("Alice", ["ai"])
    _, bob = make_user("Bob", ["music"])
    assert client.get("/me/interests", headers=alice).json()["interests"] == ["ai"]
    assert client.get("/me/interests", headers=bob).json()["interests"] == ["music"]


def test_get_me(client, make_user):
    uid, headers = make_user("Alice", ["ai"])
    assert client.get("/me", headers=headers).json() == {
        "id": uid, "display_name": "Alice", "interests": ["ai"]}


def test_private_responses_are_not_cacheable(client, make_user):
    signup = client.post("/users", json={"display_name": "A"})
    assert signup.headers["cache-control"] == "no-store"
    _, headers = make_user()
    assert client.get("/me", headers=headers).headers["cache-control"] == "no-store"
    missing = client.get("/me")
    assert missing.headers["www-authenticate"] == "Bearer"
    assert missing.headers["cache-control"] == "no-store"


def test_signup_saves_initial_interests_in_one_request(client):
    created = client.post("/users", json={"display_name": "A", "interests": [" AI ", "ai", "Music"]})
    assert created.status_code == 201
    token = created.json()["token"]
    me = client.get("/me", headers={"Authorization": f"Bearer {token}"})
    assert me.json()["interests"] == ["ai", "music"]


def test_invalid_interests_never_create_a_partial_account(client):
    for tags in [["x" * 41], ["ai"] * 21]:
        result = client.post("/users", json={"display_name": "A", "interests": tags})
        assert result.status_code == 422
    with SessionLocal() as db:
        assert db.scalar(select(User)) is None


def test_bearer_scheme_is_case_insensitive_but_token_is_not(client, make_user):
    _, headers = make_user()
    token = headers["Authorization"].split()[1]
    assert client.get("/me", headers={"Authorization": "bearer " + token}).status_code == 200
    for bad in ("Bearer", "Bearer " + token + " extra", "Basic " + token):
        assert client.get("/me", headers={"Authorization": bad}).status_code == 401


def test_invalid_request_does_not_echo_submitted_private_values(client):
    secret = "private-recovery-value"
    response = client.post("/sessions/recover", json={"code": [secret]})
    assert response.status_code == 422
    assert secret not in response.text
    assert response.json()["detail"][0]["loc"] == ["body", "code"]
