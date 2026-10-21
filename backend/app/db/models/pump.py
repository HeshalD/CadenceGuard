from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Pump(Base):
    """Placeholder model."""

    __tablename__ = "pumps"

    id: Mapped[int] = mapped_column(primary_key=True)
