import uuid

from fastapi import APIRouter, Body, Depends, HTTPException, Request, Response, status
from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.core.auth import AuthUser, get_current_user
from app.core.config import get_settings
from app.core.security import verify_password
from app.db.models import DeviceToken, User
from app.db.session import get_db
from app.shared.accounts import UserError, audit, normalize_email, set_password, utcnow

from . import service
from .schemas import (
    ChangePasswordIn,
    DeviceSession,
    LoginIn,
    LogoutIn,
    MobileSessionOut,
    RefreshIn,
    SessionOut,
    UserOut,
)

router = APIRouter(tags=["auth"])

REFRESH_COOKIE = "cg_refresh"
# The cookie is only ever sent to the auth endpoints, never with ordinary API calls.
REFRESH_COOKIE_PATH = "/api/v1/auth"


def _client_ip(request: Request) -> str | None:
    # The API listens on 127.0.0.1 only, so the only caller that can set this header is nginx.
    ip = request.headers.get("x-real-ip") or (request.client.host if request.client else None)
    return ip[:45] if ip else None


def _set_refresh_cookie(response: Response, token: str) -> None:
    s = get_settings()
    response.set_cookie(
        REFRESH_COOKIE,
        token,
        max_age=s.refresh_token_ttl_days * 86400,
        httponly=True,
        secure=s.cookie_secure,
        samesite="strict",
        path=REFRESH_COOKIE_PATH,
    )


def _clear_refresh_cookie(response: Response) -> None:
    response.delete_cookie(REFRESH_COOKIE, path=REFRESH_COOKIE_PATH)


def _session_out(user: User, issued: service.IssuedSession) -> SessionOut:
    common = dict(access_token=issued.access_token, expires_in=issued.expires_in, user=UserOut.model_validate(user))
    if issued.client == "mobile":  # phones get the refresh token in the body; browsers only ever get the cookie
        return MobileSessionOut(
            **common,  # type: ignore[arg-type]
            refresh_token=issued.refresh_token,
            refresh_expires_in=get_settings().mobile_refresh_token_ttl_days * 86400,
        )
    return SessionOut(**common)  # type: ignore[arg-type]


@router.get("/health")
def health() -> dict[str, str]:
    return {"platform": "auth", "status": "ok"}


@router.post("/login", response_model=MobileSessionOut | SessionOut)
def login(
    body: LoginIn, request: Request, response: Response, db: Session = Depends(get_db)
) -> MobileSessionOut | SessionOut:
    ip = _client_ip(request)
    email = normalize_email(body.email)

    if service.recent_failures(db, email) >= get_settings().login_max_failures:
        audit(db, "login_throttled", subject=email, ip=ip)
        db.commit()
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "Too many failed sign-in attempts. Try again in a few minutes.",
            headers={"Retry-After": str(get_settings().login_window_minutes * 60)},
        )

    user = service.authenticate(db, email, body.password)
    if user is None:
        audit(db, "login_failed", subject=email, ip=ip)
        db.commit()
        # One message for "no such user", "wrong password" and "deactivated": nothing to enumerate.
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Incorrect email or password.")

    if body.portal is not None and user.role != body.portal:
        # Right password, wrong door. Refuse before any session or cookie exists.
        audit(db, "login_wrong_portal", actor_id=user.id, subject=email, ip=ip, detail=f"role={user.role} portal={body.portal}")
        db.commit()
        article = "an" if user.role[0] in "aeiou" else "a"
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            f"This is {article} {user.role} account. Use the {user.role} sign-in page.",
        )

    dropped = service.enforce_mobile_session_cap(db, user.id) if body.client == "mobile" else 0
    issued = service.issue_session(
        db, user, request.headers.get("user-agent"), client=body.client, device_name=body.device_name
    )
    user.last_login_at = utcnow()
    detail = body.client + (f" dropped={dropped}" if dropped else "")
    audit(db, "login_ok", actor_id=user.id, subject=email, ip=ip, detail=detail)
    db.commit()
    db.refresh(user)
    if body.client == "web":
        _set_refresh_cookie(response, issued.refresh_token)
    return _session_out(user, issued)


@router.post("/refresh", response_model=MobileSessionOut | SessionOut)
def refresh(
    request: Request,
    response: Response,
    body: RefreshIn | None = Body(default=None),
    db: Session = Depends(get_db),
) -> MobileSessionOut | SessionOut:
    """Browsers send the cookie; the mobile app sends {"refresh_token": ...}. Each kind of token is only
    accepted through its own door."""
    cookie = request.cookies.get(REFRESH_COOKIE)
    raw, expect = (cookie, "web") if cookie else (body.refresh_token if body else None, "mobile")
    if not raw:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not signed in.")
    try:
        user, issued = service.rotate(db, raw, request.headers.get("user-agent"), _client_ip(request), expect)
    except HTTPException:
        if expect == "web":
            _clear_refresh_cookie(response)
        raise
    if issued.client == "web":
        _set_refresh_cookie(response, issued.refresh_token)
    return _session_out(user, issued)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    request: Request,
    response: Response,
    body: LogoutIn | None = Body(default=None),
    db: Session = Depends(get_db),
) -> Response:
    row = service.end_session(db, request.cookies.get(REFRESH_COOKIE) or (body.refresh_token if body else None))
    if row is not None and body and body.push_token:
        # Only this person's own phone token: knowing a token alone must not let anyone remove another's.
        db.execute(delete(DeviceToken).where(DeviceToken.token == body.push_token, DeviceToken.user_id == row.user_id))
        db.commit()
    response.status_code = status.HTTP_204_NO_CONTENT
    _clear_refresh_cookie(response)
    return response


@router.get("/me", response_model=UserOut)
def me(auth: AuthUser = Depends(get_current_user), db: Session = Depends(get_db)) -> User:
    """The signed-in user, read fresh from the database."""
    user = db.get(User, auth.id)
    if user is None or not user.is_active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Account is not active.")
    return user


@router.post("/change-password", status_code=status.HTTP_204_NO_CONTENT)
def change_password(
    body: ChangePasswordIn,
    request: Request,
    response: Response,
    auth: AuthUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    user = db.get(User, auth.id)
    if user is None or not user.is_active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Account is not active.")
    if not verify_password(user.password_hash, body.current_password):
        audit(db, "password_change_failed", actor_id=user.id, subject=user.email, ip=_client_ip(request))
        db.commit()
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Current password is incorrect.")
    try:
        set_password(db, user, body.new_password)
    except UserError as e:
        raise HTTPException(e.status_code, e.message) from None
    audit(db, "password_changed", actor_id=user.id, subject=user.email, ip=_client_ip(request))
    db.commit()
    response.status_code = status.HTTP_204_NO_CONTENT
    _clear_refresh_cookie(response)  # every session ended, including this browser's
    return response


@router.get("/sessions", response_model=list[DeviceSession])
def my_sessions(auth: AuthUser = Depends(get_current_user), db: Session = Depends(get_db)) -> list[DeviceSession]:
    """The browsers and phones signed in as me, most recently used first."""
    return [
        DeviceSession(
            id=s.id, client=s.client, device_name=s.device_name, user_agent=s.user_agent,  # type: ignore[arg-type]
            started_at=s.started_at, last_used_at=s.last_used_at, current=s.id == auth.sid,  # type: ignore[arg-type]
        )
        for s in service.active_sessions(db, auth.id)
    ]


@router.delete("/sessions/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
def end_my_session(
    session_id: uuid.UUID, request: Request, auth: AuthUser = Depends(get_current_user), db: Session = Depends(get_db)
) -> Response:
    """Sign one of my own devices out (a lost phone). Someone else's session id is simply 'not found'."""
    if not service.revoke_session(db, auth.id, session_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No such session.")
    audit(db, "session_revoked", actor_id=auth.id, ip=_client_ip(request), detail=str(session_id))
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
