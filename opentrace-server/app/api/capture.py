"""Page capture API — supports chunked uploads and field reassembly."""

import json
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.markdown_writer import write_page_markdown
from app.core.summarizer import summarize_page
from app.db.database import get_db
from app.db.models import CapturedPage, PendingPageCapture, ResearchSession
from app.schemas.capture import CapturePageRequest, CapturePageResponse, PagePayload

router = APIRouter(prefix="/api/capture", tags=["capture"])

LARGE_FIELDS = ("raw_text", "markdown", "html_excerpt")


def _init_field_buffers(page: PagePayload) -> dict[str, list[str]]:
    return {
        "raw_text": [page.raw_text or ""],
        "markdown": [page.markdown or ""],
        "html_excerpt": [page.html_excerpt or ""],
    }


def _merge_field_buffers(buffers: dict[str, list[str]]) -> dict[str, str]:
    return {field: "".join(parts) for field, parts in buffers.items()}


def _is_manifest_complete(manifest: dict[str, int], received: dict[str, list[int]]) -> bool:
    for field, total in manifest.items():
        got = set(received.get(field, []))
        if not all(i in got for i in range(total)):
            return False
    return True


def _save_captured_page(
    db: Session,
    session_id: str,
    page_data: PagePayload,
) -> CapturePageResponse:
    existing = (
        db.query(CapturedPage)
        .filter(CapturedPage.session_id == session_id, CapturedPage.url == page_data.url)
        .first()
    )
    if existing:
        return CapturePageResponse(
            page_id=existing.id,
            obsidian_file_path=existing.obsidian_file_path or "",
            is_duplicate=True,
        )

    captured_at = page_data.captured_at or datetime.utcnow()
    analysis = summarize_page(page_data)
    tags = ["webclip", "opentrace", *analysis.get("tags", [])]

    page = CapturedPage(
        session_id=session_id,
        title=page_data.title,
        url=page_data.url,
        hostname=page_data.hostname,
        canonical=page_data.canonical or page_data.url,
        meta_description=page_data.meta_description,
        captured_at=captured_at,
        raw_text=page_data.raw_text or "",
        html_excerpt=page_data.html_excerpt or "",
        markdown=page_data.markdown or "",
        summary=analysis.get("one_sentence_summary", ""),
        source_type=analysis.get("source_type", "other"),
        research_value=analysis.get("research_value", "medium"),
        analysis_json=json.dumps(analysis, ensure_ascii=False),
        tags=json.dumps(tags, ensure_ascii=False),
        scroll_depth=page_data.scroll_depth,
        headings=json.dumps(page_data.headings, ensure_ascii=False),
        paragraphs=json.dumps(page_data.paragraphs, ensure_ascii=False),
        tables=json.dumps(page_data.tables, ensure_ascii=False),
        code_blocks=json.dumps(page_data.code_blocks, ensure_ascii=False),
        images=json.dumps([img.model_dump() for img in page_data.images], ensure_ascii=False),
        links=json.dumps(page_data.links[:100], ensure_ascii=False),
    )
    db.add(page)
    db.flush()

    obsidian_path = write_page_markdown(session_id, page, tags)
    page.obsidian_file_path = obsidian_path
    db.commit()
    db.refresh(page)

    return CapturePageResponse(
        page_id=page.id,
        obsidian_file_path=obsidian_path,
        is_duplicate=False,
    )


def _finalize_pending(db: Session, pending: PendingPageCapture) -> CapturePageResponse:
    buffers = json.loads(pending.field_buffers)
    merged = _merge_field_buffers(buffers)
    page_data = PagePayload.model_validate_json(pending.page_json)
    page_data.raw_text = merged.get("raw_text", "")
    page_data.markdown = merged.get("markdown", "")
    page_data.html_excerpt = merged.get("html_excerpt", "")

    db.delete(pending)
    db.flush()
    return _save_captured_page(db, pending.session_id, page_data)


@router.post("/page", response_model=CapturePageResponse)
def capture_page(body: CapturePageRequest, db: Session = Depends(get_db)) -> CapturePageResponse:
    """Accept page content; supports chunk reassembly, dedup, DB and Obsidian writes."""
    try:
        session = db.query(ResearchSession).filter(ResearchSession.id == body.session_id).first()
        if not session:
            raise HTTPException(status_code=404, detail="Session not found")
        if session.status == "ended":
            raise HTTPException(status_code=400, detail="Session has ended; capture is not allowed")

        # chunked upload mode
        if body.capture_token:
            return _handle_chunked_capture(db, body)

        return _save_captured_page(db, body.session_id, body.page)
    except HTTPException:
        raise
    except Exception as exc:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Failed to capture page: {exc}") from exc


def _handle_chunked_capture(db: Session, body: CapturePageRequest) -> CapturePageResponse:
    token = body.capture_token
    assert token is not None

    pending = db.query(PendingPageCapture).filter(PendingPageCapture.capture_token == token).first()

    if pending is None:
        if not body.chunk_manifest:
            raise HTTPException(status_code=400, detail="Chunked upload missing chunk_manifest")

        # dedup: same session + url
        existing = (
            db.query(CapturedPage)
            .filter(
                CapturedPage.session_id == body.session_id,
                CapturedPage.url == body.page.url,
            )
            .first()
        )
        if existing:
            return CapturePageResponse(
                page_id=existing.id,
                obsidian_file_path=existing.obsidian_file_path or "",
                is_duplicate=True,
            )

        buffers = _init_field_buffers(body.page)
        received_map = {field: [0] for field in LARGE_FIELDS}

        pending = PendingPageCapture(
            capture_token=token,
            session_id=body.session_id,
            url=body.page.url,
            page_json=body.page.model_dump_json(),
            field_buffers=json.dumps(buffers, ensure_ascii=False),
            chunk_manifest=json.dumps(body.chunk_manifest, ensure_ascii=False),
            received_map=json.dumps(received_map, ensure_ascii=False),
        )
        db.add(pending)
    else:
        buffers = json.loads(pending.field_buffers)
        received_map = json.loads(pending.received_map)

        for chunk in body.field_chunks:
            field = chunk.field
            idx = chunk.field_chunk_index
            parts: list[str] = buffers.setdefault(field, [])
            while len(parts) <= idx:
                parts.append("")
            parts[idx] = chunk.data
            received_map.setdefault(field, [])
            if idx not in received_map[field]:
                received_map[field].append(idx)
                received_map[field].sort()

        pending.field_buffers = json.dumps(buffers, ensure_ascii=False)
        pending.received_map = json.dumps(received_map, ensure_ascii=False)

    manifest = json.loads(pending.chunk_manifest)
    received = json.loads(pending.received_map)

    if not body.finalize or not _is_manifest_complete(manifest, received):
        db.commit()
        return CapturePageResponse(pending=True)

    return _finalize_pending(db, pending)
