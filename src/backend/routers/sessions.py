"""A single active login and one optional, time-limited backup per user."""

from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException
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
