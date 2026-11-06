from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.config import get_settings

_url = get_settings().database_url
# A small pool: the production Postgres allows 20 connections and is shared with other clients.
_pool = {} if _url.startswith("sqlite") else {"pool_size": 5, "max_overflow": 5}
engine = create_engine(_url, pool_pre_ping=True, **_pool)
SessionLocal = sessionmaker(bind=engine, autoflush=False)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
