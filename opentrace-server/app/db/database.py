"""SQLite database connection and session management."""

from collections.abc import Generator
from pathlib import Path

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import settings


class Base(DeclarativeBase):
    pass


engine = create_engine(
    settings.database_url,
    connect_args={"check_same_thread": False},
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

# Lightweight migration: add missing columns to captured_pages
_NEW_PAGE_COLUMNS = {
    "canonical": "VARCHAR(2048)",
    "meta_description": "TEXT",
    "html_excerpt": "TEXT",
    "markdown": "TEXT",
    "paragraphs": "TEXT",
    "tables": "TEXT",
    "code_blocks": "TEXT",
    "images": "TEXT",
    "source_type": "VARCHAR(32)",
    "research_value": "VARCHAR(16)",
    "analysis_json": "TEXT",
}


def _migrate_schema() -> None:
    inspector = inspect(engine)
    if "captured_pages" not in inspector.get_table_names():
        return
    existing = {col["name"] for col in inspector.get_columns("captured_pages")}
    with engine.begin() as conn:
        for name, col_type in _NEW_PAGE_COLUMNS.items():
            if name not in existing:
                conn.execute(text(f"ALTER TABLE captured_pages ADD COLUMN {name} {col_type}"))


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db() -> None:
    """Create all tables and run lightweight schema migrations."""
    from app.db import models  # noqa: F401

    db_path = settings.database_url.replace("sqlite:///", "")
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    Base.metadata.create_all(bind=engine)
    _migrate_schema()
