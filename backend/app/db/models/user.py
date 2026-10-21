from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class User(Base):
    """Placeholder model."""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
