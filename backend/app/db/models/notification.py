from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Notification(Base):
    """Placeholder model."""

    __tablename__ = "notifications"

    id: Mapped[int] = mapped_column(primary_key=True)
