import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, func, text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class RefreshToken(Base):
    """One issued refresh token. Only a SHA-256 of the token is stored.

    Tokens rotate on every use and belong to a `family` (one per sign-in). Presenting a token that was
    already rotated, outside a short grace window, revokes the whole family: that means it was stolen.
    """

    __tablename__ = "refresh_tokens"
    __table_args__ = (CheckConstraint("client IN ('web', 'mobile')", name="client_valid"),)

    id: Mapped[uuid.UUID] = mapped_column(
        primary_key=True, default=uuid.uuid4, server_default=text("gen_random_uuid()")
    )
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    family_id: Mapped[uuid.UUID] = mapped_column(index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    user_agent: Mapped[str | None] = mapped_column(String(255))
    # 'web' tokens live in an httpOnly cookie, 'mobile' tokens in the app's secure storage and travel in the body.
    client: Mapped[str] = mapped_column(String(10), server_default="web")
    device_name: Mapped[str | None] = mapped_column(String(100))
