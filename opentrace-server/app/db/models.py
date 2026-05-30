"""SQLAlchemy ORM models."""

from datetime import datetime

from sqlalchemy import DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.database import Base


class ResearchSession(Base):
    __tablename__ = "research_sessions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    title: Mapped[str] = mapped_column(String(255), default="Untitled research session")
    status: Mapped[str] = mapped_column(String(32), default="active")
    started_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    obsidian_file_path: Mapped[str | None] = mapped_column(String(512), nullable=True)

    pages: Mapped[list["CapturedPage"]] = relationship(
        back_populates="session",
        order_by="CapturedPage.captured_at",
    )


class CapturedPage(Base):
    __tablename__ = "captured_pages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(String(36), ForeignKey("research_sessions.id"))
    title: Mapped[str] = mapped_column(String(512), default="")
    url: Mapped[str] = mapped_column(String(2048))
    hostname: Mapped[str] = mapped_column(String(255), default="")
    canonical: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    meta_description: Mapped[str | None] = mapped_column(Text, nullable=True)
    captured_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    raw_text: Mapped[str] = mapped_column(Text, default="")
    html_excerpt: Mapped[str | None] = mapped_column(Text, nullable=True)
    markdown: Mapped[str | None] = mapped_column(Text, nullable=True)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    tags: Mapped[str | None] = mapped_column(Text, nullable=True)
    scroll_depth: Mapped[float] = mapped_column(Float, default=0.0)
    headings: Mapped[str | None] = mapped_column(Text, nullable=True)
    paragraphs: Mapped[str | None] = mapped_column(Text, nullable=True)
    tables: Mapped[str | None] = mapped_column(Text, nullable=True)
    code_blocks: Mapped[str | None] = mapped_column(Text, nullable=True)
    images: Mapped[str | None] = mapped_column(Text, nullable=True)
    links: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_type: Mapped[str | None] = mapped_column(String(32), nullable=True)
    research_value: Mapped[str | None] = mapped_column(String(16), nullable=True)
    analysis_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    obsidian_file_path: Mapped[str | None] = mapped_column(String(512), nullable=True)

    session: Mapped["ResearchSession"] = relationship(back_populates="pages")


class PendingPageCapture(Base):
    """Buffer for reassembling chunked page uploads."""

    __tablename__ = "pending_page_captures"

    capture_token: Mapped[str] = mapped_column(String(36), primary_key=True)
    session_id: Mapped[str] = mapped_column(String(36))
    url: Mapped[str] = mapped_column(String(2048))
    page_json: Mapped[str] = mapped_column(Text)
    field_buffers: Mapped[str] = mapped_column(Text, default="{}")
    chunk_manifest: Mapped[str] = mapped_column(Text, default="{}")
    received_map: Mapped[str] = mapped_column(Text, default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
