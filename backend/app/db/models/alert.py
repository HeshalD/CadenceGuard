from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Alert(Base):
    """Placeholder model."""

    __tablename__ = "alerts"

    id: Mapped[int] = mapped_column(primary_key=True)
