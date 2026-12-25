"""On-demand lesson deepening and RAG-grounded workspace tutor chat commands."""

from __future__ import annotations

import asyncio
import json
import logging
from datetime import UTC, datetime
from typing import Any

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from pydantic import BaseModel, Field

from src.agents.agent_tools import contain_untrusted_text
from src.agents.agent_tools.youtube_tools import search_youtube_videos
from src.agents.model_router import resolve_chat_model_for_role
from src.agents.schemas import LessonSessionItem
from src.generation.persistence import persist_record
from src.orchestration.common.persistence import learning_session_records
from src.orchestration.id_validator import validate_id
from src.orchestration.shared import get_ledger
from src.retrieval import retrieval_client

logger = logging.getLogger("mensetsu.orchestration.learning_commands")

_DEEPEN_TASKS: dict[str, asyncio.Task[None]] = {}


class DeepenedLessonOutput(BaseModel):
    """Structured output for on-demand deep-dive expansion of one learning unit."""

    estimated_minutes: int = Field(default=75, ge=15, le=240)
    summary: str = Field(min_length=80)
    lesson_notes: str = Field(min_length=200)
    deep_dive_markdown: str = Field(min_length=900)
    core_concepts: list[str] = Field(min_length=3, max_length=10)
    sessions: list[LessonSessionItem] = Field(min_length=3, max_length=5)


def _normalize_record_id(val: Any) -> str:
    if not isinstance(val, str):
        return ""
    return val.split(":", 1)[-1].strip("`")


def _extract_rows(res: Any) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    if isinstance(res, list):
        for item in res:
            if isinstance(item, dict) and isinstance(item.get("result"), list):
                for row in item["result"]:
                    if isinstance(row, dict):
                        rows.append(dict(row))
    return rows


class WorkflowLearningCommandsMixin:
    """Service commands for on-demand lesson deepening and tutor chat."""

    @staticmethod
    async def _run_deepen_job(
        clean_ws: str,
        clean_lid: str,
        unit: dict[str, Any],
        llm_config_json: str | None,
    ) -> None:
        """Run on-demand deep-dive expansion in the background and persist to SurrealDB."""
        ledger = get_ledger()
        title = str(unit.get("title") or "")
        skill = str(unit.get("skill") or "")
        summary = str(unit.get("summary") or "")
        existing_deep_dive = str(unit.get("deep_dive_markdown") or unit.get("content_markdown") or "")

        rag_hits, videos = await asyncio.gather(
            retrieval_client.search_hybrid(
                workspace_id=clean_ws,
                query=f"{title} {skill}".strip(),
                limit=6,
            ),
            search_youtube_videos(f"{skill} {title} system design deep dive", limit=3),
        )
        evidence_snippets = [
            f"- {h.get('title') or 'Evidence'}: {str(h.get('content') or '')[:450]}"
            for h in rag_hits
        ]

        llm_config = json.loads(llm_config_json) if llm_config_json else None
        model = resolve_chat_model_for_role("lesson-writer", llm_config, timeout_s=110.0)
        structured = model.with_structured_output(DeepenedLessonOutput)

        system_prompt = (
            "You are a Principal Systems Architect and Interview Coach. "
            "Substantially expand and upgrade the requested learning unit beyond its existing summary. "
            "Produce a refreshed executive summary, crisp Lesson Notes (`lesson_notes` with mental model, "
            "invariants, and production checklist), an exhaustive `deep_dive_markdown`, and 4 to 5 distinct "
            "Guided Sessions (each 1,500-2,500 characters) covering internal mechanics, state machines, "
            "concrete CLI/config/code traces, production failure modes, and runbook checks."
        )
        user_prompt = (
            f"Title: {title}\n"
            f"Target Skill: {skill}\n"
            f"Summary: {summary}\n\n"
            f"Existing notes:\n{existing_deep_dive[:2500]}\n\n"
            f"Retrieved workspace evidence:\n"
            + ("\n".join(evidence_snippets) if evidence_snippets else "None")
        )
        raw_expanded = await structured.ainvoke(
            [SystemMessage(content=system_prompt), HumanMessage(content=user_prompt)]
        )
        expanded = DeepenedLessonOutput.model_validate(raw_expanded)

        chapters_payload = [
            {
                "id": s.session_id,
                "session_id": s.session_id,
                "title": s.title,
                "estimated_minutes": s.estimated_minutes,
                "focus_area": s.focus_area,
                "content": s.content_markdown,
                "content_markdown": s.content_markdown,
            }
            for s in expanded.sessions
        ]
        deepened_at = datetime.now(UTC).isoformat()
        first_video = videos[0] if videos else {}

        await ledger.db.execute_query(
            "UPDATE type::record('learning_unit', $lid) SET "
            "estimated_minutes = $estimated_minutes, "
            "summary = $summary, "
            "lesson_notes = $lesson_notes, "
            "deep_dive_markdown = $deep_dive_markdown, "
            "content_markdown = $deep_dive_markdown, "
            "chapters = $chapters, "
            "video_resources = $video_resources, "
            "video_url = $video_url, "
            "video_title = $video_title, "
            "deepened_at = type::datetime($deepened_at);",
            vars={
                "lid": clean_lid,
                "estimated_minutes": expanded.estimated_minutes,
                "summary": expanded.summary,
                "lesson_notes": expanded.lesson_notes,
                "deep_dive_markdown": expanded.deep_dive_markdown,
                "chapters": chapters_payload,
                "video_resources": videos or unit.get("video_resources"),
                "video_url": first_video.get("url") or unit.get("video_url"),
                "video_title": first_video.get("title") or unit.get("video_title"),
                "deepened_at": deepened_at,
            },
        )
        await ledger.db.execute_query(
            "DELETE learning_session WHERE learning_unit_id = type::record('learning_unit', $lid);",
            vars={"lid": clean_lid},
        )
        for ses_id, ses_fields in learning_session_records(
            clean_ws, clean_lid, {"sessions": expanded.sessions}
        ):
            await persist_record(ledger.db, "learning_session", ses_id, ses_fields)
        logger.info("Background deepen completed for learning_unit %s", clean_lid)

    @staticmethod
    async def deepen_learning_unit(
        workspace_id: str,
        lesson_id: str,
        llm_config_json: str | None = None,
    ) -> dict[str, Any]:
        """Queue background deep-dive expansion for a single learning unit."""
        clean_ws = validate_id(workspace_id, "workspace_id")
        clean_lid = validate_id(lesson_id, "lesson_id")
        ledger = get_ledger()

        res = await ledger.db.execute_query(
            "SELECT * FROM type::record('learning_unit', $lid) "
            "WHERE workspace_id = type::record('workspace', $ws);",
            vars={"lid": clean_lid, "ws": clean_ws},
        )
        rows = _extract_rows(res)
        if not rows:
            raise KeyError("Learning unit not found")
        unit = rows[0]

        task_key = f"{clean_ws}:{clean_lid}"
        existing = _DEEPEN_TASKS.get(task_key)
        if existing is None or existing.done():
            async def _runner() -> None:
                try:
                    await WorkflowLearningCommandsMixin._run_deepen_job(
                        clean_ws, clean_lid, unit, llm_config_json
                    )
                except Exception as exc:
                    logger.error("Background deepen failed for %s: %s", clean_lid, exc, exc_info=True)
                finally:
                    _DEEPEN_TASKS.pop(task_key, None)

            _DEEPEN_TASKS[task_key] = asyncio.create_task(_runner())

        return {
            "status": "queued",
            "workspace_id": clean_ws,
            "lesson_id": clean_lid,
        }

    @staticmethod
    async def workspace_chat(
        workspace_id: str,
        message: str,
        history_json: str = "[]",
        lesson_id: str | None = None,
        session_title: str | None = None,
        section_context: str | None = None,
        llm_config_json: str | None = None,
    ) -> dict[str, Any]:
        """Answer a candidate's study question grounded in lesson/workspace context and Hybrid RAG."""
        clean_ws = validate_id(workspace_id, "workspace_id")
        ledger = get_ledger()

        ws_res = await ledger.db.execute_query(
            "SELECT company_name, role_title FROM type::record('workspace', $ws);",
            vars={"ws": clean_ws},
        )
        ws_rows = _extract_rows(ws_res)
        ws_row = ws_rows[0] if ws_rows else {}
        company_name = str(ws_row.get("company_name") or "Target Company")
        role_title = str(ws_row.get("role_title") or "Target Role")

        context_blocks: list[str] = [f"Workspace: {role_title} at {company_name}"]
        search_query = message

        if lesson_id:
            clean_lid = validate_id(lesson_id, "lesson_id")
            lu_res = await ledger.db.execute_query(
                "SELECT * FROM type::record('learning_unit', $lid) "
                "WHERE workspace_id = type::record('workspace', $ws);",
                vars={"lid": clean_lid, "ws": clean_ws},
            )
            lu_rows = _extract_rows(lu_res)
            if lu_rows:
                lu = lu_rows[0]
                lu_title = str(lu.get("title") or "")
                lu_skill = str(lu.get("skill") or "")
                search_query = f"{message} {lu_title} {lu_skill}".strip()
                context_blocks.append(f"Active Lesson: {lu_title} (Skill: {lu_skill})")
                if lu.get("summary"):
                    context_blocks.append(f"Summary: {str(lu['summary'])[:600]}")
                deep_dive = str(lu.get("deep_dive_markdown") or lu.get("content_markdown") or "")
                if deep_dive:
                    context_blocks.append(f"Lesson Notes:\n{deep_dive[:3500]}")
                chapters = lu.get("chapters") or []
                if isinstance(chapters, list) and session_title:
                    matched = next(
                        (
                            ch
                            for ch in chapters
                            if isinstance(ch, dict)
                            and str(ch.get("title") or "").strip().lower()
                            == session_title.strip().lower()
                        ),
                        None,
                    )
                    if matched:
                        ch_body = str(matched.get("content_markdown") or matched.get("content") or "")
                        context_blocks.append(
                            f"Active Session ({matched.get('title')}):\n{ch_body[:2500]}"
                        )
        else:
            lu_res = await ledger.db.execute_query(
                "SELECT title, skill, summary, completed, order_index FROM learning_unit "
                "WHERE workspace_id = type::record('workspace', $ws) ORDER BY order_index ASC;",
                vars={"ws": clean_ws},
            )
            lu_rows = _extract_rows(lu_res)
            if lu_rows:
                syllabus_lines = [
                    f"- {r.get('title')} ({r.get('skill') or 'General'}) [{'done' if r.get('completed') else 'open'}]"
                    for r in lu_rows[:12]
                ]
                context_blocks.append("Study Plan Syllabus:\n" + "\n".join(syllabus_lines))

        if section_context:
            context_blocks.append(
                f"Focused Context:\n{contain_untrusted_text(section_context[:1500], label='UNTRUSTED_USER_INPUT')}"
            )

        rag_hits = await retrieval_client.search_hybrid(
            workspace_id=clean_ws,
            query=search_query[:400],
            limit=6,
        )
        citations: list[dict[str, Any]] = []
        if rag_hits:
            rag_lines = []
            for h in rag_hits:
                title = str(h.get("title") or "Workspace Evidence")
                content = str(h.get("content") or "")
                rag_lines.append(f"[{title}] {content[:450]}")
                citations.append(
                    {
                        "id": str(h.get("artifact_id") or h.get("id") or ""),
                        "title": title,
                        "snippet": content[:240],
                    }
                )
            context_blocks.append("Retrieved Evidence:\n" + "\n".join(rag_lines))

        llm_config = json.loads(llm_config_json) if llm_config_json else None
        model = resolve_chat_model_for_role("curriculum", llm_config, timeout_s=60.0)

        system_prompt = (
            "You are Mensetsu's technical interview tutor. Help the candidate understand concepts deeply, "
            "connect ideas to production failure modes, and answer concisely using Markdown. "
            "Ground company-specific claims strictly in the provided context/evidence; never invent company facts."
        )
        messages: list[Any] = [
            SystemMessage(content=system_prompt),
            SystemMessage(content="Study Context:\n\n" + "\n\n".join(context_blocks)),
        ]

        try:
            raw_hist = json.loads(history_json) if history_json else []
        except Exception:
            raw_hist = []
        if isinstance(raw_hist, list):
            for turn in raw_hist[-8:]:
                if not isinstance(turn, dict):
                    continue
                role = str(turn.get("role") or "")
                content = str(turn.get("content") or "")[:2000]
                if not content.strip():
                    continue
                if role == "user":
                    messages.append(
                        HumanMessage(
                            content=contain_untrusted_text(content, label="UNTRUSTED_USER_INPUT")
                        )
                    )
                elif role == "assistant":
                    messages.append(AIMessage(content=content))

        messages.append(
            HumanMessage(
                content=contain_untrusted_text(message[:3000], label="UNTRUSTED_USER_INPUT")
            )
        )
        resp = await model.ainvoke(messages)
        reply = getattr(resp, "content", str(resp))
        return {"reply": str(reply), "citations": citations}
