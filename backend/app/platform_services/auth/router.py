from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy.orm import Session

from app.core.auth import AuthUser, get_current_user
from app.core.config import get_settings
from app.core.security import verify_password
from app.db.models import User
from app.db.session import get_db
from app.shared.accounts import UserError, audit, normalize_email, set_password, utcnow

from . import service
from .schemas import ChangePasswordIn, LoginIn, SessionOut, UserOut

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
    return SessionOut(
        access_token=issued.access_token, expires_in=issued.expires_in, user=UserOut.model_validate(user)
    )


@router.get("/health")
def health() -> dict[str, str]:
    return {"platform": "auth", "status": "ok"}


@router.post("/login", response_model=SessionOut)
def login(body: LoginIn, request: Request, response: Response, db: Session = Depends(get_db)) -> SessionOut:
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

    issued = service.issue_session(db, user, request.headers.get("user-agent"))
    user.last_login_at = utcnow()
    audit(db, "login_ok", actor_id=user.id, subject=email, ip=ip)
    db.commit()
    db.refresh(user)
    _set_refresh_cookie(response, issued.refresh_token)
    return _session_out(user, issued)


@router.post("/refresh", response_model=SessionOut)
def refresh(request: Request, response: Response, db: Session = Depends(get_db)) -> SessionOut:
    raw = request.cookies.get(REFRESH_COOKIE)
    if not raw:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not signed in.")
    try:
        user, issued = service.rotate(db, raw, request.headers.get("user-agent"), _client_ip(request))
    except HTTPException:
        _clear_refresh_cookie(response)
        raise
    _set_refresh_cookie(response, issued.refresh_token)
    return _session_out(user, issued)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(request: Request, response: Response, db: Session = Depends(get_db)) -> Response:
    service.end_session(db, request.cookies.get(REFRESH_COOKIE))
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
