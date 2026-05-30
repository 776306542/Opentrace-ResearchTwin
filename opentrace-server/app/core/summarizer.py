"""Page summarizer — rule mock + LLM enhancement."""

from __future__ import annotations

import json
import logging
import re
from typing import Any

from app.core.llm_client import llm_client
from app.schemas.capture import PagePayload

logger = logging.getLogger(__name__)

SOURCE_TYPES = ("paper", "project", "docs", "blog", "tool", "news", "other")
RESEARCH_VALUES = ("high", "medium", "low")

PAGE_SYSTEM_PROMPT = """You are a research and engineering material curation assistant.
Given webpage information from the user, output structured JSON. Do not invent facts not present on the page.
Requirements:
- Use English only
- Target research/engineering curation scenarios
- Do not output Markdown headings
- Output only a JSON object, no code fences
JSON fields:
{
  "one_sentence_summary": "one-sentence summary",
  "key_points": ["key point 1", "key point 2"],
  "tags": ["tag1", "tag2"],
  "source_type": "paper|project|docs|blog|tool|news|other",
  "research_value": "high|medium|low",
  "useful_for": "what research/engineering scenarios this is useful for",
  "limitations": ["limitation1", "limitation2"]
}"""


def _tokenize(text: str) -> list[str]:
    return re.findall(r"[\u4e00-\u9fff]{2,}|[a-zA-Z]{3,}", text.lower())


def _top_keywords(text: str, limit: int = 5) -> list[str]:
    tokens = _tokenize(text)
    if not tokens:
        return ["webclip"]
    freq: dict[str, int] = {}
    for t in tokens:
        freq[t] = freq.get(t, 0) + 1
    ranked = sorted(freq.items(), key=lambda x: (-x[1], x[0]))
    return [w for w, _ in ranked[:limit]]


def _guess_source_type(hostname: str, title: str, text: str) -> str:
    blob = f"{hostname} {title} {text[:500]}".lower()
    if any(k in blob for k in ("arxiv", "doi", "paper", "journal", "ieee", "acm")):
        return "paper"
    if any(k in blob for k in ("github.com", "gitlab", "project", "repo")):
        return "project"
    if any(k in blob for k in ("docs.", "/docs", "documentation", "readthedocs", "wiki")):
        return "docs"
    if any(k in blob for k in ("blog", "medium.com", "substack")):
        return "blog"
    if any(k in blob for k in ("tool", "app", "saas", "product")):
        return "tool"
    if any(k in blob for k in ("news", "breaking", "headline")):
        return "news"
    return "other"


def _guess_research_value(text_len: int, headings_count: int, scroll_depth: float) -> str:
    score = 0
    if text_len > 3000:
        score += 2
    elif text_len > 800:
        score += 1
    if headings_count >= 3:
        score += 1
    if scroll_depth >= 50:
        score += 1
    if score >= 3:
        return "high"
    if score >= 1:
        return "medium"
    return "low"


def _rule_summarize(page: PagePayload) -> dict[str, Any]:
    """Rule-based mock summary when no LLM is configured."""
    text = (page.markdown or page.raw_text or "").strip()
    cleaned = re.sub(r"\s+", " ", text)
    preview = cleaned[:400] if cleaned else "(no body content)"
    title = page.title or "Untitled page"

    if len(cleaned) > 400:
        one_line = f"«{title}» mainly discusses: {preview}…"
    else:
        one_line = f"«{title}» is short: {preview}"

    keywords = _top_keywords(f"{title} {page.meta_description} {cleaned[:2000]}")
    if page.hostname:
        host_tag = page.hostname.split(".")[0]
        if host_tag not in keywords:
            keywords = [host_tag, *keywords[:4]]

    key_points: list[str] = []
    for h in page.headings[:5]:
        key_points.append(h)
    if not key_points and page.paragraphs:
        key_points = [p[:120] for p in page.paragraphs[:3]]
    if not key_points:
        key_points = [one_line]

    source_type = _guess_source_type(page.hostname, title, cleaned)
    research_value = _guess_research_value(
        len(cleaned), len(page.headings), page.scroll_depth
    )

    limitations: list[str] = []
    if len(cleaned) < 300:
        limitations.append("Body is short — recapture or add notes manually.")
    if page.scroll_depth < 30:
        limitations.append(f"Scroll depth only {page.scroll_depth:.0f}% — may be under-read.")
    if not limitations:
        limitations.append("No major limitations noted — verify against the source link.")

    return {
        "one_sentence_summary": one_line,
        "key_points": key_points[:5],
        "tags": keywords[:6],
        "source_type": source_type,
        "research_value": research_value,
        "useful_for": f"Initial survey and archiving around «{title}».",
        "limitations": limitations[:3],
    }


def _build_llm_user_prompt(page: PagePayload) -> str:
    text = (page.markdown or page.raw_text or "")[:8000]
    headings = "\n".join(f"- {h}" for h in page.headings[:15])
    return f"""Analyze the following webpage:

Title: {page.title}
URL: {page.url}
Hostname: {page.hostname}
Canonical: {page.canonical}
Meta description: {page.meta_description}
Scroll depth: {page.scroll_depth}%
Headings:
{headings or '(none)'}

Body excerpt:
{text}
"""


def _parse_llm_json(raw: str) -> dict[str, Any] | None:
    text = raw.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    try:
        data = json.loads(text)
        if isinstance(data, dict):
            return data
    except json.JSONDecodeError:
        pass
    match = re.search(r"\{[\s\S]*\}", text)
    if match:
        try:
            data = json.loads(match.group())
            if isinstance(data, dict):
                return data
        except json.JSONDecodeError:
            pass
    return None


def _normalize_analysis(data: dict[str, Any], fallback: dict[str, Any]) -> dict[str, Any]:
    """Validate and merge LLM / rule output."""
    result = dict(fallback)
    result.update({k: v for k, v in data.items() if v is not None})

    result["one_sentence_summary"] = str(
        result.get("one_sentence_summary") or fallback["one_sentence_summary"]
    )
    result["key_points"] = [
        str(x) for x in (result.get("key_points") or fallback["key_points"])[:8]
    ]
    result["tags"] = [str(x) for x in (result.get("tags") or fallback["tags"])[:8]]
    st = str(result.get("source_type", "other")).lower()
    result["source_type"] = st if st in SOURCE_TYPES else fallback["source_type"]
    rv = str(result.get("research_value", "medium")).lower()
    result["research_value"] = rv if rv in RESEARCH_VALUES else fallback["research_value"]
    result["useful_for"] = str(result.get("useful_for") or fallback["useful_for"])
    result["limitations"] = [
        str(x) for x in (result.get("limitations") or fallback["limitations"])[:5]
    ]
    return result


def summarize_page(page_payload: PagePayload) -> dict[str, Any]:
    """
    Produce structured page summary.
    Uses rules when LLM_PROVIDER=none; calls LLMClient when enabled, with fallback on failure.
    """
    fallback = _rule_summarize(page_payload)

    if not llm_client.enabled:
        return fallback

    raw = llm_client.chat(PAGE_SYSTEM_PROMPT, _build_llm_user_prompt(page_payload))
    parsed = _parse_llm_json(raw)
    if parsed:
        return _normalize_analysis(parsed, fallback)

    logger.warning("LLM JSON parse failed, using plain-text fallback")
    fallback["one_sentence_summary"] = raw[:500] if raw else fallback["one_sentence_summary"]
    fallback["key_points"] = [raw[:300]] if raw else fallback["key_points"]
    return fallback
