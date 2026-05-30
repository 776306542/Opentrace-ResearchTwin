"""Pydantic request/response schemas for the API."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class ImageInfo(BaseModel):
    alt: str = ""
    src: str = ""


class PagePayload(BaseModel):
    title: str = ""
    url: str
    hostname: str = ""
    canonical: str = ""
    meta_description: str = ""
    captured_at: datetime | None = None
    raw_text: str = ""
    html_excerpt: str = ""
    markdown: str = ""
    headings: list[str] = Field(default_factory=list)
    paragraphs: list[str] = Field(default_factory=list)
    tables: list[str] = Field(default_factory=list)
    code_blocks: list[str] = Field(default_factory=list)
    images: list[ImageInfo] = Field(default_factory=list)
    links: list[str] = Field(default_factory=list)
    scroll_depth: float = 0.0


class FieldChunk(BaseModel):
    field: Literal["raw_text", "markdown", "html_excerpt"]
    field_chunk_index: int
    data: str


class CapturePageRequest(BaseModel):
    session_id: str
    page: PagePayload
    capture_token: str | None = None
    chunk_manifest: dict[str, int] | None = None
    field_chunks: list[FieldChunk] = Field(default_factory=list)
    finalize: bool = True


class CapturePageResponse(BaseModel):
    page_id: int = 0
    obsidian_file_path: str = ""
    is_duplicate: bool = False
    pending: bool = False


class SessionStartResponse(BaseModel):
    session_id: str
    status: str
    started_at: datetime


class SessionEndResponse(BaseModel):
    session_id: str
    summary: str
    obsidian_file_path: str
    page_count: int


class SessionDetailResponse(BaseModel):
    session_id: str
    title: str
    status: str
    started_at: datetime
    ended_at: datetime | None
    summary: str | None
    obsidian_file_path: str | None
    page_count: int


class HealthResponse(BaseModel):
    status: str
    version: str = "0.2.0"
    vault_path: str = ""
    llm_provider: str = "none"
    server_port_hint: int = 9876
