import uuid
from datetime import datetime

from sqlalchemy import BigInteger, DateTime, ForeignKey, Index, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class AuditLog(Base):
    """Append-only record of security-relevant events (sign-ins, user changes). Never updated."""

    __tablename__ = "audit_log"
    __table_args__ = (
        # Serves the sign-in throttle: "failures for this email in the last N minutes".
        Index("ix_audit_log_action_subject_at", "action", "subject", "at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)
    action: Mapped[str] = mapped_column(String(50))
    # Who did it (null for anonymous events such as a failed sign-in; kept if the user is deleted).
    actor_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    # What it was about: the email for sign-ins, the target user's email for admin actions.
    subject: Mapped[str | None] = mapped_column(String(320))
    ip: Mapped[str | None] = mapped_column(String(45))
    detail: Mapped[str | None] = mapped_column(Text)
