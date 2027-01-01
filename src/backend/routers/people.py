"""Nearby people: ONLY NearbyConnect users who opted in (Step 9)."""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from auth import get_current_user
from db import get_db
from models.user import User, utcnow
from routers.profile import MAX_INTERESTS
from routers.sharing import LOCATION_MAX_AGE, is_fresh
from services.matching import find_matches

router = APIRouter()

MAX_PEOPLE_RADIUS_M = 5000


@router.get("/me/nearby-users")
def nearby_users(radius_m: int = Query(2000, gt=0, le=MAX_PEOPLE_RADIUS_M),
                 min_shared: int = Query(1, ge=1, le=MAX_INTERESTS),
                 me: User = Depends(get_current_user),
                 db: Session = Depends(get_db)):
    # Fairness + privacy: you can only see others while you are visible too.
    if not is_fresh(me):
        raise HTTPException(
            status_code=409,
            detail="Turn on location sharing (with a recent location) to see nearby people.",
        )

    # Keep the exact distance and interest checks in the matcher, but do
    # not load stale or incomplete locations into the request.
    candidates = db.scalars(
        select(User).where(
            User.share_location.is_(True), User.id != me.id,
            User.location_updated_at >= utcnow() - LOCATION_MAX_AGE,
            User.last_lat.is_not(None), User.last_lon.is_not(None),
        )
    ).all()
    matches = find_matches(me, list(candidates), radius_m)
    if min_shared > 1:
        matches = [m for m in matches if len(m["shared_interests"]) >= min_shared]
    return {"radius_m": radius_m, "count": len(matches), "users": matches}
