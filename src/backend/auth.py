"""NearbyConnect bearer authentication.

Sign-up and recovery return a raw login token once. Authenticated calls send
it in the Authorization header. Only its SHA-256 digest is stored in users.
Session rotation and recovery live in routers/sessions.py.
"""

import hashlib
import secrets

from fastapi import Depends, Header, HTTPException
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from db import get_db
from models.user import User


def new_token() -> str:
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _user_from_header(authorization: str | None, db: Session) -> User | None:
    if not authorization or not authorization.strip():
        return None
    scheme, *parts = authorization.split()
    if scheme.lower() != "bearer" or len(parts) != 1:
        return None
    token = parts[0]
    return db.scalar(select(User).where(User.token_hash == hash_token(token)))


def get_current_user(authorization: str | None = Header(default=None),
                     db: Session = Depends(get_db)) -> User:
    """Use in an endpoint to REQUIRE a logged-in user (401 otherwise)."""
    user = _user_from_header(authorization, db)
    if user is None:
        raise HTTPException(status_code=401, detail="Missing or invalid token",
                            headers={"WWW-Authenticate": "Bearer"})
    return user


def get_optional_user(authorization: str | None = Header(default=None),
                      db: Session = Depends(get_db)) -> User | None:
    """Use in an endpoint where login is optional."""
    return _user_from_header(authorization, db)


def update_current_user(db: Session, user: User, **values) -> None:
    """Only change the session that authorized this request."""
    result = db.execute(
        update(User).where(User.id == user.id, User.token_hash == user.token_hash)
        .values(**values).execution_options(synchronize_session=False)
    )
    if result.rowcount != 1:
        raise HTTPException(401, "Missing or invalid token", headers={"WWW-Authenticate": "Bearer"})
    db.commit()
