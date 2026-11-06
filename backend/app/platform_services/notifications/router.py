"""The signed-in user's own notifications (the bell) and their phones for push. Everyone sees only their own."""

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from app.core.auth import AuthUser, get_current_user
from app.db.models import Alert, DeviceToken, Notification, Pump
from app.db.session import get_db
from app.shared.accounts import utcnow

from .schemas import DeviceIn, DeviceRemove, MarkRead, NotificationAlert, NotificationOut, UnreadCount

router = APIRouter(tags=["notifications"])


@router.get("/health")
def health() -> dict[str, str]:
    return {"platform": "notifications", "status": "ok"}


def _mine(user: AuthUser):
    return (Notification.user_id == user.id, Notification.channel == "in_app")


@router.get("", response_model=list[NotificationOut])
def list_notifications(
    unread_only: bool = False,
    limit: int = Query(default=30, ge=1, le=100),
    user: AuthUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[NotificationOut]:
    stmt = (
        select(Notification, Alert, Pump.name)
        .join(Alert, Alert.id == Notification.alert_id)
        .outerjoin(Pump, Pump.id == Alert.pump_id)
        .where(*_mine(user))
        .order_by(Notification.created_at.desc())
        .limit(limit)
    )
    if unread_only:
        stmt = stmt.where(Notification.read_at.is_(None))
    return [
        NotificationOut(
            id=n.id, event=n.event, created_at=n.created_at, read_at=n.read_at,
            alert=NotificationAlert(
                id=a.id, title=a.title, message=a.message, severity=a.severity, status=a.status, pump_name=pump_name
            ),
        )  # fmt: skip
        for n, a, pump_name in db.execute(stmt)
    ]


@router.get("/unread-count", response_model=UnreadCount)
def unread_count(user: AuthUser = Depends(get_current_user), db: Session = Depends(get_db)) -> UnreadCount:
    n = db.scalar(select(func.count()).select_from(Notification).where(*_mine(user), Notification.read_at.is_(None)))
    return UnreadCount(unread=n or 0)


@router.post("/read", response_model=UnreadCount)
def mark_read(body: MarkRead, user: AuthUser = Depends(get_current_user), db: Session = Depends(get_db)) -> UnreadCount:
    stmt = update(Notification).where(*_mine(user), Notification.read_at.is_(None)).values(read_at=utcnow())
    if not body.all:
        stmt = stmt.where(Notification.id.in_(body.ids))
    db.execute(stmt)
    db.commit()
    return unread_count(user, db)


@router.post("/devices", status_code=status.HTTP_204_NO_CONTENT)
def register_device(body: DeviceIn, user: AuthUser = Depends(get_current_user), db: Session = Depends(get_db)) -> Response:
    """Register (or move) a phone for push. A token belongs to one user: signing in on a shared phone as someone
    else moves it, so alerts never go to the previous user."""
    row = db.scalar(select(DeviceToken).where(DeviceToken.token == body.token))
    if row is None:
        db.add(DeviceToken(user_id=user.id, token=body.token, platform=body.platform))
    else:
        row.user_id, row.platform, row.last_seen_at = user.id, body.platform, utcnow()
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/devices", status_code=status.HTTP_204_NO_CONTENT)
def remove_device(body: DeviceRemove, user: AuthUser = Depends(get_current_user), db: Session = Depends(get_db)) -> Response:
    db.execute(delete(DeviceToken).where(DeviceToken.token == body.token, DeviceToken.user_id == user.id))
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
