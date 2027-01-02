"""Tests for the opt-in self-analysis endpoint (Step 24)."""

STUDENT_POSTS = {
    "consent": True,
    "posts": ["exam tomorrow and assignment due", "hostel fest was fun",
              "backlog cleared this semester", "viva went okay"],
    "post_hours": [1, 23, 2, 0],
    "hashtags": ["#studentlife", "#exams"],
}


def test_requires_login(client):
    assert client.post("/me/analyze", json=STUDENT_POSTS).status_code == 401


def test_requires_consent(client, make_user):
    _, h = make_user()
    body = {**STUDENT_POSTS, "consent": False}
    assert client.post("/me/analyze", json=body, headers=h).status_code == 422


def test_requires_posts(client, make_user):
    _, h = make_user()
    assert client.post("/me/analyze", json={"consent": True, "posts": []}, headers=h).status_code == 422


def test_returns_occupation_and_interests(client, make_user):
    _, h = make_user()
    body = client.post("/me/analyze", json=STUDENT_POSTS, headers=h).json()
    occ = body["occupation"]
    assert occ["label"] == "student"
    assert abs(sum(occ["probabilities"].values()) - 1.0) < 0.01  # rounded to 3dp
    assert occ["reasons"]
    assert "exam" in body["suggested_interests"] or "hostel" in body["suggested_interests"]
    assert "stored" in body["note"].lower()


def test_probabilities_cover_all_classes(client, make_user):
    _, h = make_user()
    occ = client.post("/me/analyze", json=STUDENT_POSTS, headers=h).json()["occupation"]
    assert set(occ["probabilities"]) == {"student", "teacher", "researcher", "industry", "other"}


def test_nothing_stored_about_posts(client, make_user):
    # The user row must not gain the posts; /me should be unchanged.
    uid, h = make_user("Asha", ["ai"])
    client.post("/me/analyze", json=STUDENT_POSTS, headers=h)
    me = client.get("/me", headers=h).json()
    assert me == {"id": uid, "display_name": "Asha", "interests": ["ai"]}


def test_self_analysis_requires_explicit_boolean_consent(client, make_user):
    _, headers = make_user()
    for value in ("true", 1):
        body = {**STUDENT_POSTS, "consent": value}
        assert client.post("/me/analyze", json=body, headers=headers).status_code == 422


def test_self_analysis_rejects_individually_oversized_inputs(client, make_user):
    _, headers = make_user()
    for body in ({"posts": ["x" * 10001]}, {"hashtags": ["#" + "x" * 100]}):
        response = client.post("/me/analyze", headers=headers, json={**STUDENT_POSTS, **body})
        assert response.status_code == 422


def test_blank_posts_are_not_a_valid_self_analysis_sample(client, make_user):
    _, headers = make_user()
    body = {**STUDENT_POSTS, "posts": [" ", "\n"]}
    assert client.post("/me/analyze", headers=headers, json=body).status_code == 422


def test_interest_suggestions_follow_first_occurrence_and_ignore_punctuation():
    from routers.profiling import suggest_interests
    from services.profiling.types import Profile
    profile = Profile(posts=["Cricket! Campus, exam. Cricket again."])
    assert suggest_interests(profile)[:3] == ["cricket", "campus", "exam"]
