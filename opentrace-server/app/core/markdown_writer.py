"""Write Markdown files into the Obsidian Vault."""

from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path

from app.config import settings
from app.core.trace_builder import TraceSummary
from app.db.models import CapturedPage, ResearchSession

# Windows illegal filename characters
_WIN_ILLEGAL = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def _safe_filename(text: str, max_len: int = 80) -> str:
    text = _WIN_ILLEGAL.sub("-", text.strip())
    text = re.sub(r"\s+", "-", text)
    text = re.sub(r"-+", "-", text).strip("-")
    return (text or "untitled")[:max_len]


def _slugify(text: str, max_len: int = 60) -> str:
    text = re.sub(r"[^\w\u4e00-\u9fff\-]+", "-", text.strip())
    text = re.sub(r"-+", "-", text).strip("-")
    return _safe_filename(text or "untitled", max_len)


def _yaml_escape(value: str) -> str:
    return value.replace('"', '\\"')


def _ensure_dir(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)


def _load_analysis(page: CapturedPage) -> dict:
    if page.analysis_json:
        try:
            return json.loads(page.analysis_json)
        except json.JSONDecodeError:
            pass
    return {
        "one_sentence_summary": page.summary or "(no summary)",
        "key_points": [],
        "tags": [],
        "source_type": page.source_type or "other",
        "research_value": page.research_value or "medium",
        "useful_for": "",
        "limitations": [],
    }


def write_page_markdown(
    session_id: str,
    page: CapturedPage,
    tags: list[str] | None = None,
    excerpt_length: int | None = None,
) -> str:
    """Write a single-page WebClip Markdown file; return vault-relative path."""
    excerpt_length = excerpt_length or settings.page_excerpt_length
    out_dir = settings.vault_path / "00_Inbox" / "WebClips"
    _ensure_dir(out_dir)

    analysis = _load_analysis(page)
    merged_tags = list(dict.fromkeys(["opentrace", "webclip", *(tags or analysis.get("tags") or [])]))

    ts = page.captured_at.strftime("%Y%m%d-%H%M%S")
    filename = f"{_slugify(page.title or page.hostname)}-{ts}.md"
    file_path = out_dir / filename

    tags_yaml = "\n".join(f"  - {t}" for t in merged_tags)
    body_source = page.markdown or page.raw_text or ""
    excerpt = body_source[:excerpt_length]
    captured_str = page.captured_at.strftime("%Y-%m-%d %H:%M:%S")
    raw_len = len(page.raw_text or "")
    md_len = len(page.markdown or "")

    key_points = analysis.get("key_points") or []
    key_lines = "\n".join(f"- {kp}" for kp in key_points) or "- (none)"
    limitations = analysis.get("limitations") or []
    limit_lines = "\n".join(f"- {lim}" for lim in limitations) or "- (none)"

    content = f"""---
title: "{_yaml_escape(page.title or 'Untitled page')}"
url: "{_yaml_escape(page.url)}"
hostname: "{_yaml_escape(page.hostname)}"
source_type: "{analysis.get('source_type', 'other')}"
captured_at: "{captured_str}"
session_id: "{session_id}"
status: inbox
research_value: {analysis.get('research_value', 'medium')}
tags:
{tags_yaml}
---

# {page.title or "Untitled page"}

## One-sentence summary

{analysis.get("one_sentence_summary", page.summary or "(no summary)")}

## Key points

{key_lines}

## Research value

{analysis.get("research_value", "medium")}

## Useful for

{analysis.get("useful_for") or "To be refined"}

## Limitations

{limit_lines}

## Page info

- URL: {page.url}
- Hostname: {page.hostname}
- Captured at: {captured_str}
- Scroll depth: {page.scroll_depth:.0f}%
- Raw text length: {raw_len}
- Markdown length: {md_len}

## Body excerpt

{excerpt}

## Source link

{page.url}
"""

    file_path.write_text(content, encoding="utf-8")
    return str(file_path.relative_to(settings.vault_path)).replace("\\", "/")


def write_session_markdown(
    session: ResearchSession,
    pages: list[CapturedPage],
    trace: TraceSummary,
) -> str:
    """Write research session summary Markdown."""
    out_dir = settings.vault_path / "10_ResearchSessions"
    _ensure_dir(out_dir)

    ts = (session.ended_at or datetime.utcnow()).strftime("%Y%m%d-%H%M%S")
    filename = f"research-session-{ts}.md"
    file_path = out_dir / filename

    started_str = session.started_at.strftime("%Y-%m-%d %H:%M:%S")
    ended_str = (session.ended_at or datetime.utcnow()).strftime("%Y-%m-%d %H:%M:%S")
    title = _yaml_escape(session.title)

    path_lines = []
    for item in trace.research_path:
        path_lines.append(
            f"{item['order']}. {item['title']} - {item['url']}\n"
            f"   - Summary: {item['summary']}\n"
            f"   - Value: {item['value']}"
        )
    path_block = "\n".join(path_lines) if path_lines else "1. (no pages)"

    key_lines = []
    for m in trace.key_materials:
        key_lines.append(
            f"- **{m['title']}** ({m.get('value', 'medium')}) — {m['url']}\n"
            f"  - Type: {m.get('source_type', 'other')}\n"
            f"  - Summary: {m['summary']}"
        )
    key_block = "\n".join(key_lines) if key_lines else "- (no materials)"

    conclusion_lines = "\n".join(f"- {c}" for c in trace.preliminary_conclusions)
    debt_lines = "\n".join(f"- {d}" for d in trace.information_debt)
    steps_lines = "\n".join(f"{i + 1}. {s}" for i, s in enumerate(trace.next_steps))

    content = f"""---
title: "{title}"
type: research_session
session_id: "{session.id}"
started_at: "{started_str}"
ended_at: "{ended_str}"
page_count: {len(pages)}
tags:
  - research-session
  - opentrace
---

# Research session summary

## Topic judgment

{trace.topic_judgment}

## Research path

{path_block}

## Key materials (ranked)

{key_block}

## Preliminary conclusions

{conclusion_lines}

## Information debt

{debt_lines}

## Next steps

{steps_lines}

## Mermaid research path

```mermaid
{trace.mermaid_diagram}
```
"""

    file_path.write_text(content, encoding="utf-8")
    return str(file_path.relative_to(settings.vault_path)).replace("\\", "/")
