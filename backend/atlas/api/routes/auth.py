"""Session sign-in for the single seeded user, in a browser or from the phone app."""

import datetime
import uuid
from typing import Annotated

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel, StringConstraints
from sqlalchemy import delete, func, select, text

from atlas.api.deps import AuthDep, DbDep, SettingsDep
from atlas.api.errors import ApiError
from atlas.api.security import RateLimiter, hash_token, new_token, verify_password
from atlas.db.models import Session as SessionRow
from atlas.db.models import User
from atlas.db.session import anonymous_session, user_session
from atlas.graph.store import owner_name
from atlas.logging import get_logger
from atlas.settings import Settings, get_settings

router = APIRouter(prefix="/auth", tags=["auth"])
log = get_logger("atlas.api.auth")
login_limiter = RateLimiter(get_settings().login_rate_limit_per_minute)


class LoginRequest(BaseModel):
    email: str
    password: str


class Me(BaseModel):
    id: uuid.UUID
    email: str
    csrf_token: str
    # What the owner is called, once they have said it (D-166).
    name: str | None = None


class AppLoginRequest(LoginRequest):
    # What the phone calls itself, so that the owner can tell their phones apart.
    device: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True, min_length=1, max_length=60, pattern=r"^[^\x00-\x1f\x7f]+$"
        ),
    ]


class AppSignIn(BaseModel):
    """A sign-in from the phone app. The token is shown once and kept by the phone."""

    token: str
    me: Me


class Device(BaseModel):
    id: uuid.UUID
    device: str
    added_at: datetime.datetime
    # The phone this was asked from.
    this_one: bool


def _set_cookie(response: Response, settings: Settings, token: str, max_age: int) -> None:
    response.set_cookie(
        settings.session_cookie_name,
        token,
        max_age=max_age,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="strict",
        path="/",
    )


def _sign_in(
    body: LoginRequest, request: Request, ttl: datetime.timedelta, device: str | None = None
) -> tuple[str, Me]:
    client = request.client.host if request.client else "unknown"
    if login_limiter.blocked(client):
        log.warning("auth.login_rate_limited")
        raise ApiError(429, "too_many_attempts", "Too many sign-in attempts. Wait a minute.")
    login_limiter.record_attempt(client)
    email = body.email.strip().lower()
    with anonymous_session() as session:
        row = session.execute(
            text("SELECT user_id, password_hash FROM atlas_login_lookup(:email)"), {"email": email}
        ).one_or_none()
    if not verify_password(row.password_hash if row else None, body.password) or row is None:
        log.warning("auth.login_failed")
        raise ApiError(401, "invalid_credentials", "Wrong email or password.")

    login_limiter.forgive(client)
    token, csrf_token = new_token(), new_token()
    with user_session(row.user_id) as session:
        session.execute(delete(SessionRow).where(SessionRow.expires_at < func.now()))
        session.add(
            SessionRow(
                user_id=row.user_id,
                token_hash=hash_token(token),
                csrf_token=csrf_token,
                expires_at=datetime.datetime.now(datetime.UTC) + ttl,
                device=device,
            )
        )
        name = owner_name(session)
    log.info("auth.login", user_id=row.user_id, app=device is not None)
    return token, Me(id=row.user_id, email=email, csrf_token=csrf_token, name=name)


@router.post("/login")
def login(body: LoginRequest, request: Request, response: Response, settings: SettingsDep) -> Me:
    ttl = datetime.timedelta(hours=settings.session_ttl_hours)
    token, me = _sign_in(body, request, ttl)
    _set_cookie(response, settings, token, int(ttl.total_seconds()))
    return me


@router.post("/app/login")
def app_login(body: AppLoginRequest, request: Request, settings: SettingsDep) -> AppSignIn:
    """Sign in from the phone app, which keeps the token itself and is given no cookie."""
    ttl = datetime.timedelta(hours=settings.app_session_ttl_hours)
    token, me = _sign_in(body, request, ttl, body.device)
    return AppSignIn(token=token, me=me)


@router.get("/devices")
def list_devices(auth: AuthDep, db: DbDep) -> list[Device]:
    """The phones that are signed in."""
    rows = db.scalars(
        select(SessionRow)
        .where(SessionRow.device.is_not(None), SessionRow.expires_at > func.now())
        .order_by(SessionRow.created_at)
    )
    return [
        Device(
            id=row.id,
            device=row.device or "",
            added_at=row.created_at,
            this_one=row.id == auth.session_id,
        )
        for row in rows
    ]


@router.delete("/devices/{device_id}", status_code=204)
def sign_out_device(device_id: uuid.UUID, auth: AuthDep, db: DbDep) -> None:
    """End a phone's sign-in from anywhere, as when it is lost."""
    ended = db.scalar(
        delete(SessionRow)
        .where(SessionRow.id == device_id, SessionRow.device.is_not(None))
        .returning(SessionRow.id)
    )
    if ended is None:
        raise ApiError(404, "device_not_found", "That phone is not signed in.")
    log.info("auth.device_signed_out", user_id=auth.user_id)


@router.post("/logout", status_code=204)
def logout(auth: AuthDep, db: DbDep, response: Response, settings: SettingsDep) -> None:
    db.execute(delete(SessionRow).where(SessionRow.id == auth.session_id))
    _set_cookie(response, settings, "", 0)


@router.get("/me")
def me(auth: AuthDep, db: DbDep) -> Me:
    email = db.execute(select(User.email).where(User.id == auth.user_id)).scalar_one()
    return Me(id=auth.user_id, email=email, csrf_token=auth.csrf_token, name=owner_name(db))
