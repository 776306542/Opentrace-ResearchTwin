"""Research session API routes."""

import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.markdown_writer import write_session_markdown
from app.core.trace_builder import build_trace_summary, format_session_title
from app.db.database import get_db
from app.db.models import CapturedPage, ResearchSession
from app.schemas.capture import SessionDetailResponse, SessionEndResponse, SessionStartResponse

router = APIRouter(prefix="/api/session", tags=["session"])


@router.post("/start", response_model=SessionStartResponse)
def start_session(db: Session = Depends(get_db)) -> SessionStartResponse:
    """Create a new research session."""
    try:
        session_id = str(uuid.uuid4())
        now = datetime.utcnow()
        session = ResearchSession(
            id=session_id,
            title=format_session_title(now),
            status="active",
            started_at=now,
        )
        db.add(session)
        db.commit()
        db.refresh(session)
        return SessionStartResponse(
            session_id=session.id,
            status=session.status,
            started_at=session.started_at,
        )
    except Exception as exc:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Failed to create session: {exc}") from exc


@router.post("/end/{session_id}", response_model=SessionEndResponse)
def end_session(session_id: str, db: Session = Depends(get_db)) -> SessionEndResponse:
    """End research session and generate summary Markdown."""
    try:
        session = db.query(ResearchSession).filter(ResearchSession.id == session_id).first()
        if not session:
            raise HTTPException(status_code=404, detail="Session not found")

        pages: list[CapturedPage] = (
            db.query(CapturedPage)
            .filter(CapturedPage.session_id == session_id)
            .order_by(CapturedPage.captured_at)
            .all()
        )

        trace = build_trace_summary(session, pages)
        session.ended_at = datetime.utcnow()
        session.status = "ended"
        session.summary = trace.full_summary

        obsidian_path = write_session_markdown(session, pages, trace)
        session.obsidian_file_path = obsidian_path

        db.commit()

        return SessionEndResponse(
            session_id=session.id,
            summary=trace.full_summary,
            obsidian_file_path=obsidian_path,
            page_count=len(pages),
        )
    except HTTPException:
        raise
    except Exception as exc:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Failed to end session: {exc}") from exc


@router.get("/{session_id}", response_model=SessionDetailResponse)
def get_session(session_id: str, db: Session = Depends(get_db)) -> SessionDetailResponse:
    """Get session details."""
    try:
        session = db.query(ResearchSession).filter(ResearchSession.id == session_id).first()
        if not session:
            raise HTTPException(status_code=404, detail="Session not found")

        page_count = (
            db.query(CapturedPage).filter(CapturedPage.session_id == session_id).count()
        )

        return SessionDetailResponse(
            session_id=session.id,
            title=session.title,
            status=session.status,
            started_at=session.started_at,
            ended_at=session.ended_at,
            summary=session.summary,
            obsidian_file_path=session.obsidian_file_path,
            page_count=page_count,
        )
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Failed to get session: {exc}") from exc
