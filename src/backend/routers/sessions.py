"""A single active login and one optional, time-limited backup per user."""

from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, SecretStr
from sqlalchemy import update
from sqlalchemy.orm import Session

from auth import get_current_user, hash_token, new_token
from db import get_db
from models.user import User, utcnow

router = APIRouter()
RECOVERY_LIFETIME = timedelta(days=30)


def _recovery_hash(code: str) -> str:
    return hash_token("recovery:" + code)


def _change_current(db: Session, user: User, **values) -> None:
    """Only change the session that authorized this request."""
    result = db.execute(
        update(User).where(User.id == user.id, User.token_hash == user.token_hash)
        .values(**values).execution_options(synchronize_session=False)
    )
    if result.rowcount != 1:
        raise HTTPException(401, "Missing or invalid token", headers={"WWW-Authenticate": "Bearer"})
    db.commit()


@router.post("/me/recovery-code", status_code=201)
def issue_code(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Replace any prior code. Only this response contains the full code."""
    code = new_token()
    expires = utcnow() + RECOVERY_LIFETIME
    _change_current(db, user, recovery_hash=_recovery_hash(code), recovery_expires_at=expires)
    return {"code": code, "expires_at": expires}


@router.delete("/me/recovery-code", status_code=204)
def revoke_code(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _change_current(db, user, recovery_hash=None, recovery_expires_at=None)


class RecoveryRequest(BaseModel):
    code: SecretStr


def _new_session_values(token: str) -> dict:
    """A replacement session starts without a location or notification device."""
    return dict(token_hash=hash_token(token), push_token=None, share_location=False,
                last_lat=None, last_lon=None, location_updated_at=None)


@router.post("/sessions/recover")
def recover(body: RecoveryRequest, db: Session = Depends(get_db)):
    """Consume a valid code and rotate the login in one conditional write."""
    token = new_token()
    digest = _recovery_hash(body.code.get_secret_value().strip())
    result = db.execute(
        update(User)
        .where(User.recovery_hash == digest, User.recovery_expires_at > utcnow())
        .values(**_new_session_values(token), recovery_hash=None, recovery_expires_at=None)
        .returning(User.id, User.display_name)
        .execution_options(synchronize_session=False)
    ).one_or_none()
    if result is None:
        raise HTTPException(400, "This recovery code is invalid or expired.")
    db.commit()
    return {"id": result.id, "display_name": result.display_name, "token": token}


@router.delete("/me/session", status_code=204)
def sign_out(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Discard the replacement token. A separately saved recovery code survives."""
    _change_current(db, user, **_new_session_values(new_token()))
