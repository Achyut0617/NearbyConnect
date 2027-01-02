import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware

from db import migrate_database
from routers import area, connect, location, people, profile, profiling, push_tokens, sessions, sharing


@asynccontextmanager
async def lifespan(app: FastAPI):
    migrate_database()  # create/upgrade DB tables via Alembic (step 27)
    yield


app = FastAPI(title="NearbyConnect API", lifespan=lifespan)

# CORS: lets the app's WEB version (browser) call this API. Phones don't need it.
# Login uses a header token, not cookies, so "*" is acceptable for development.
# For production, set CORS_ORIGINS to your real web address(es), comma separated.
app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip() for origin in os.getenv("CORS_ORIGINS", "*").split(",")
                   if origin.strip()],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def protect_private_responses(request, call_next):
    response = await call_next(request)
    if ("authorization" in request.headers or request.method != "GET"
            or response.status_code >= 400 or request.url.path in ("/health", "/ready")):
        response.headers["Cache-Control"] = "no-store"
    return response


@app.exception_handler(RequestValidationError)
async def safe_validation_error(request: Request, exc: RequestValidationError):
    # Do not return submitted location, recovery codes, or self-analysis posts.
    errors = [{key: error[key] for key in ("loc", "msg", "type") if key in error}
              for error in exc.errors()]
    return JSONResponse({"detail": errors}, status_code=422)


app.include_router(location.router)
app.include_router(profile.router)
app.include_router(sessions.router)
app.include_router(sharing.router)
app.include_router(people.router)
app.include_router(connect.router)
app.include_router(push_tokens.router)
app.include_router(area.router)
app.include_router(profiling.router)


@app.get("/health")
def health():
    """Simple check that the server is alive. No logic yet."""
    return {"status": "ok"}


@app.get("/ready")
def ready():
    """Only route traffic once the database and the users table are available."""
    from fastapi.responses import JSONResponse
    from sqlalchemy import select
    from sqlalchemy.exc import SQLAlchemyError

    from db import SessionLocal
    from models.user import User

    try:
        with SessionLocal() as db:
            db.execute(select(User.id).limit(1)).first()
    except SQLAlchemyError:
        return JSONResponse({"status": "unavailable"}, status_code=503)
    return {"status": "ready"}
