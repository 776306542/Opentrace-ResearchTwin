"""Research session trace builder — rule templates + LLM enhancement."""

from __future__ import annotations

import json
import logging
import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime

from app.core.llm_client import llm_client
from app.db.models import CapturedPage, ResearchSession

logger = logging.getLogger(__name__)

SESSION_SYSTEM_PROMPT = """You are a research-trace analysis assistant for science and engineering work.
Given the user's research session materials, output JSON in English only. Do not invent facts not present in the input.
Do not output Markdown headings — only a JSON object:
{
  "topic_judgment": "judgment of the research topic for this session",
  "preliminary_conclusions": ["conclusion1", "conclusion2", "conclusion3"],
  "information_debt": ["debt1", "debt2", "debt3"],
  "next_steps": ["step1", "step2", "step3"]
}"""


@dataclass
class TraceSummary:
    topic_judgment: str
    research_path: list[dict[str, str]]
    key_materials: list[dict[str, str]]
    preliminary_conclusions: list[str]
    information_debt: list[str]
    next_steps: list[str]
    mermaid_diagram: str
    full_summary: str
    # legacy field compatibility
    research_path_lines: list[str] = field(default_factory=list)


def _parse_page_analysis(page: CapturedPage) -> dict:
    if page.analysis_json:
        try:
            return json.loads(page.analysis_json)
        except json.JSONDecodeError:
            pass
    return {
        "one_sentence_summary": page.summary or "(no summary)",
        "research_value": "medium",
        "source_type": page.source_type or "other",
        "tags": [],
    }


def _value_score(research_value: str, text_len: int) -> float:
    weight = {"high": 3.0, "medium": 2.0, "low": 1.0}.get(research_value, 1.0)
    return weight * (1 + min(text_len, 20000) / 5000)


def _build_mermaid(pages: list[CapturedPage]) -> str:
    if not pages:
        return 'graph TD\n  A["Research start"] --> B["No pages"]'

    lines = ['graph TD', '  START["Research start"]']
    prev = "START"
    for i, p in enumerate(pages):
        node_id = f"P{i + 1}"
        label = (p.title or p.hostname or f"Page {i + 1}").replace('"', "'")[:40]
        lines.append(f'  {node_id}["{label}"]')
        lines.append(f"  {prev} --> {node_id}")
        prev = node_id
    return "\n".join(lines)


def _collect_tags(pages: list[CapturedPage]) -> list[str]:
    counter: Counter[str] = Counter()
    for p in pages:
        analysis = _parse_page_analysis(p)
        for tag in analysis.get("tags") or []:
            counter[str(tag)] += 1
    return [t for t, _ in counter.most_common(10)]


def _rule_trace_summary(session: ResearchSession, pages: list[CapturedPage]) -> TraceSummary:
    path_items: list[dict[str, str]] = []
    for i, p in enumerate(pages):
        analysis = _parse_page_analysis(p)
        path_items.append(
            {
                "order": str(i + 1),
                "title": p.title or p.url,
                "url": p.url,
                "summary": analysis.get("one_sentence_summary", "(no summary)"),
                "value": analysis.get("research_value", "medium"),
            }
        )

    sorted_pages = sorted(
        pages,
        key=lambda p: _value_score(
            _parse_page_analysis(p).get("research_value", "medium"),
            len(p.markdown or p.raw_text or ""),
        ),
        reverse=True,
    )
    key_materials = []
    for p in sorted_pages:
        analysis = _parse_page_analysis(p)
        key_materials.append(
            {
                "title": p.title or p.url,
                "url": p.url,
                "summary": analysis.get("one_sentence_summary", "(no summary)"),
                "value": analysis.get("research_value", "medium"),
                "source_type": analysis.get("source_type", "other"),
            }
        )

    titles = [p.title for p in pages if p.title]
    tag_counter: Counter[str] = Counter()
    for p in pages:
        analysis = _parse_page_analysis(p)
        for tag in analysis.get("tags") or []:
            tag_counter[str(tag)] += 1
    tags = [t for t, _ in tag_counter.most_common(10)]
    if titles:
        topic = f"This session focused on themes such as «{', '.join(titles[:3])}»"
        if tags:
            topic += f", with frequent tags: {', '.join(tags[:5])}."
        else:
            topic += "."
    else:
        topic = (
            f"This session captured {len(pages)} page(s); the topic is still unclear — "
            "consider narrowing your search."
        )

    conclusions: list[str] = []
    if pages:
        conclusions.append(f"Browsed {len(pages)} page(s); formed an initial material set.")
    high_value = [p for p in pages if _parse_page_analysis(p).get("research_value") == "high"]
    if high_value:
        conclusions.append(
            f"{len(high_value)} high-value source(s) — prioritize deep reading."
        )
    if tags:
        conclusions.append(f"Recurring topic tags: {', '.join(tags[:5])}.")
    hostnames = list({p.hostname for p in pages if p.hostname})[:5]
    if hostnames:
        conclusions.append(f"Main source hostnames: {', '.join(hostnames)}.")
    if len(conclusions) < 3:
        conclusions.append(
            "Consider turning captures into standalone knowledge cards for future reference."
        )

    information_debt: list[str] = []
    for p in pages:
        text_len = len(p.markdown or p.raw_text or "")
        if text_len < 300:
            information_debt.append(
                f"«{p.title or p.url}» body is short ({text_len} chars) — recapture may help."
            )
        if p.scroll_depth < 25:
            information_debt.append(
                f"«{p.title or p.url}» scroll depth only {p.scroll_depth:.0f}% — likely skimmed."
            )
    repeated = [t for t, c in tag_counter.most_common(5) if c >= 2]
    if repeated:
        information_debt.append(
            f"Themes «{', '.join(repeated)}» appear on multiple pages but lack knowledge cards (20_KnowledgeCards)."
        )
    if len(information_debt) < 3:
        information_debt.append(
            "Some pages lack structured summaries — enable LLM and re-analyze."
        )
        information_debt.append(
            "Move high-value pages manually into 20_KnowledgeCards."
        )

    next_steps = [
        "Turn high-value sources into knowledge cards under 20_KnowledgeCards.",
        f"Deep-search and cross-check the core theme «{titles[0] if titles else 'research topic'}».",
        "Re-read information-debt pages and recapture after scrolling further.",
        "Draw a path diagram under 30_TraceGraphs to visualize knowledge evolution.",
        "Create dedicated notes for recurring tag themes.",
    ]

    mermaid = _build_mermaid(pages)
    path_lines = [f"{i + 1}. [{p.title or p.url}]({p.url})" for i, p in enumerate(pages)]
    full = (
        f"Research session {session.id} started {session.started_at:%Y-%m-%d %H:%M}, "
        f"captured {len(pages)} page(s). {topic}"
    )

    return TraceSummary(
        topic_judgment=topic,
        research_path=path_items,
        key_materials=key_materials,
        preliminary_conclusions=conclusions[:5],
        information_debt=information_debt[:8],
        next_steps=next_steps[:5],
        mermaid_diagram=mermaid,
        full_summary=full,
        research_path_lines=path_lines,
    )


def _build_llm_session_prompt(session: ResearchSession, pages: list[CapturedPage]) -> str:
    lines = []
    for i, p in enumerate(pages):
        analysis = _parse_page_analysis(p)
        lines.append(
            f"{i + 1}. {p.title}\n   URL: {p.url}\n"
            f"   Summary: {analysis.get('one_sentence_summary', '')}\n"
            f"   Value: {analysis.get('research_value', 'medium')}\n"
            f"   Tags: {', '.join(analysis.get('tags') or [])}"
        )
    return f"""Research session ID: {session.id}
Started at: {session.started_at}
Page count: {len(pages)}

Pages:
{chr(10).join(lines)}
"""


def _parse_session_llm(raw: str, fallback: TraceSummary) -> TraceSummary:
    text = raw.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        match = re.search(r"\{[\s\S]*\}", text)
        if not match:
            return fallback
        try:
            data = json.loads(match.group())
        except json.JSONDecodeError:
            return fallback

    if not isinstance(data, dict):
        return fallback

    fallback.topic_judgment = str(data.get("topic_judgment") or fallback.topic_judgment)
    if data.get("preliminary_conclusions"):
        fallback.preliminary_conclusions = [str(x) for x in data["preliminary_conclusions"][:5]]
    if data.get("information_debt"):
        fallback.information_debt = [str(x) for x in data["information_debt"][:8]]
    if data.get("next_steps"):
        fallback.next_steps = [str(x) for x in data["next_steps"][:5]]
    return fallback


def build_trace_summary(session: ResearchSession, pages: list[CapturedPage]) -> TraceSummary:
    """Build research session summary from captured pages."""
    trace = _rule_trace_summary(session, pages)

    if not llm_client.enabled or not pages:
        return trace

    try:
        raw = llm_client.chat(SESSION_SYSTEM_PROMPT, _build_llm_session_prompt(session, pages))
        trace = _parse_session_llm(raw, trace)
        trace.full_summary = (
            f"Research session {session.id} started {session.started_at:%Y-%m-%d %H:%M}, "
            f"captured {len(pages)} page(s). {trace.topic_judgment}"
        )
    except Exception as exc:
        logger.warning("Session LLM summary failed, using rule template: %s", exc)

    return trace


def format_session_title(started_at: datetime) -> str:
    return f"Research session - {started_at:%Y-%m-%d %H:%M}"
