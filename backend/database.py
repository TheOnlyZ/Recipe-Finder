from pathlib import Path
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, DeclarativeBase

from backend.config import get_settings

DATA_DIR = Path(__file__).parent.parent / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = str(DATA_DIR / "recipes.db")

engine = create_engine(f"sqlite:///{DB_PATH}", echo=False)
SessionLocal = sessionmaker(bind=engine)

_v2_engine = None
_v2_session_local = None


class Base(DeclarativeBase):
    pass


def init_db():
    from backend.models import Book, Recipe
    Base.metadata.create_all(engine)


def get_session():
    return SessionLocal()


class V2Base(DeclarativeBase):
    pass


def get_v2_engine():
    global _v2_engine
    if _v2_engine is None:
        settings = get_settings()
        _v2_engine = create_engine(settings.recipe_db_url, echo=False)
    return _v2_engine


def get_v2_sessionmaker():
    global _v2_session_local
    if _v2_session_local is None:
        _v2_session_local = sessionmaker(bind=get_v2_engine())
    return _v2_session_local


def get_v2_session():
    return get_v2_sessionmaker()()
