"""A failed database probe must not cause the process to restart in a loop."""

from sqlalchemy.exc import SQLAlchemyError

import db


def test_empty_database_is_ready(client):
    response = client.get("/ready")
    assert response.status_code == 200
    assert response.json() == {"status": "ready"}


def test_database_failure_is_private_and_does_not_affect_liveness(client, monkeypatch):
    def unavailable():
        raise SQLAlchemyError("internal connection diagnostic")

    monkeypatch.setattr(db, "SessionLocal", unavailable)
    response = client.get("/ready")
    assert response.status_code == 503
    assert response.json() == {"status": "unavailable"}
    assert client.get("/health").json() == {"status": "ok"}
