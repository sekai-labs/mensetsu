"""On-demand lesson deepening and RAG-grounded workspace tutor chat commands."""

from __future__ import annotations

import asyncio
import json
import logging
import re
from datetime import UTC, datetime
from typing import Any, TypeVar

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from pydantic import BaseModel, Field

from src.agents.agent_tools import contain_untrusted_text
from src.agents.agent_tools.youtube_tools import search_youtube_videos
from src.agents.model_router import resolve_chat_model_for_role
from src.agents.schemas import LessonSessionItem
from src.generation.persistence import persist_record
from src.orchestration.common.persistence import learning_session_records, learning_unit_record
from src.orchestration.id_validator import validate_id
from src.orchestration.shared import get_ledger
from src.retrieval import retrieval_client

logger = logging.getLogger("mensetsu.orchestration.learning_commands")

_DEEPEN_TASKS: dict[str, asyncio.Task[None]] = {}


class SessionOutlineSpec(BaseModel):
    """Lightweight outline for streaming a single guided session independently."""

    session_id: str = Field(min_length=2)
    title: str = Field(min_length=4)
    focus_area: str = Field(min_length=10)
    estimated_minutes: int = Field(default=20, ge=10, le=90)


class SingleLessonOutline(BaseModel):
    """Structured lesson overview and session outlines (sessions streamed separately)."""

    estimated_minutes: int = Field(default=60, ge=15, le=240)
    summary: str = Field(min_length=80)
    lesson_notes: str = Field(min_length=160)
    deep_dive_markdown: str = Field(min_length=700)
    session_outlines: list[SessionOutlineSpec] = Field(min_length=3, max_length=5)


class NewLessonSpec(BaseModel):
    """Lightweight outline for a new lesson to synthesize in parallel."""

    skill: str = Field(min_length=2)
    title: str = Field(min_length=4)
    prerequisites: list[str] = Field(default_factory=list)
    rationale: str = Field(default="")


class DeepenedLessonOutput(BaseModel):
    """Structured output for expanding the target lesson and planning follow-up work."""

    estimated_minutes: int = Field(default=75, ge=15, le=240)
    summary: str = Field(min_length=80)
    lesson_notes: str = Field(min_length=200)
    deep_dive_markdown: str = Field(min_length=900)
    core_concepts: list[str] = Field(min_length=3, max_length=10)
    session_outlines: list[SessionOutlineSpec] = Field(min_length=3, max_length=5)
    upgrade_lesson_ids: list[str] = Field(
        default_factory=list,
        max_length=2,
        description="Up to 2 existing lesson_ids in this workspace that are too thin and should be upgraded.",
    )
    new_lesson_specs: list[NewLessonSpec] = Field(
        default_factory=list,
        max_length=2,
        description="Up to 2 new lessons to create for missing prerequisites or adjacent topics.",
    )


_TModel = TypeVar("_TModel", bound=BaseModel)


def _chunk_text(content: Any) -> str:
    """Extract plain text from a LangChain streaming chunk content value."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict) and isinstance(item.get("text"), str):
                parts.append(item["text"])
        return "".join(parts)
    return ""


def _extract_json_object(raw_text: str) -> str:
    """Strip optional markdown fences and isolate the outermost JSON object."""
    text = raw_text.strip()
    fence_match = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, re.DOTALL)
    if fence_match:
        return fence_match.group(1).strip()
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end > start:
        return text[start : end + 1]
    return text


async def _stream_json_model(
    model: BaseChatModel,
    schema: type[_TModel],
    system_prompt: str,
    user_prompt: str,
    *,
    sem: asyncio.Semaphore | None = None,
    max_attempts: int = 2,
) -> _TModel:
    """Stream an LLM response over SSE to prevent origin proxy 524 timeouts, then validate JSON."""
    schema_json = json.dumps(schema.model_json_schema(), ensure_ascii=False)
    full_system = (
        f"{system_prompt}\n\n"
        "Respond with ONLY a single valid JSON object (no markdown fences, no prose) "
        f"conforming strictly to this JSON Schema:\n{schema_json}"
    )
    last_err: Exception | None = None
    for attempt in range(max_attempts):
        prompt = user_prompt
        if attempt > 0 and last_err is not None:
            prompt = (
                f"{user_prompt}\n\n"
                f"Previous output failed JSON/schema validation ({last_err}). "
                "Return ONLY a single valid JSON object matching every required field and minLength."
            )
        chunks: list[str] = []
        if sem is not None:
            async with sem:
                async for chunk in model.astream(
                    [SystemMessage(content=full_system), HumanMessage(content=prompt)]
                ):
                    text = _chunk_text(chunk.content)
                    if text:
                        chunks.append(text)
        else:
            async for chunk in model.astream(
                [SystemMessage(content=full_system), HumanMessage(content=prompt)]
            ):
                text = _chunk_text(chunk.content)
                if text:
                    chunks.append(text)
        raw_payload = _extract_json_object("".join(chunks))
        try:
            return schema.model_validate_json(raw_payload)
        except Exception as exc:
            last_err = exc
            logger.warning("Streamed JSON validation failed (attempt %d): %s", attempt + 1, exc)
    assert last_err is not None
    raise last_err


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


def _chapters_payload(sessions: list[LessonSessionItem]) -> list[dict[str, Any]]:
    """Build serialized chapter dicts from structured session items."""
    return [
        {
            "id": s.session_id,
            "session_id": s.session_id,
            "title": s.title,
            "timestamp": f"{s.estimated_minutes}m",
            "estimated_minutes": s.estimated_minutes,
            "focus_area": s.focus_area,
            "summary": s.focus_area,
            "content": s.content_markdown,
            "content_markdown": s.content_markdown,
        }
        for s in sessions
    ]


def _next_unit_index(clean_ws: str, existing_units: list[dict[str, Any]]) -> int:
    """Return the next unused numeric suffix index for ``lu_<ws>_<n>`` records."""
    prefix = f"lu_{clean_ws}_"
    max_num = len(existing_units)
    for row in existing_units:
        raw_id = _normalize_record_id(row.get("id"))
        if raw_id.startswith(prefix):
            tail = raw_id[len(prefix) :]
            if tail.isdigit():
                max_num = max(max_num, int(tail))
    return max_num


class WorkflowLearningCommandsMixin:
    """Service commands for on-demand lesson deepening and tutor chat."""

    @staticmethod
    async def _persist_lesson_update(
        ledger: Any,
        clean_ws: str,
        clean_lid: str,
        unit: dict[str, Any],
        *,
        estimated_minutes: int,
        summary: str,
        lesson_notes: str,
        deep_dive_markdown: str,
        sessions: list[LessonSessionItem],
        videos: list[dict[str, Any]],
        deepened_at: str,
    ) -> None:
        """Persist expanded lesson fields and replace sessions while preserving completion."""
        existing_session_res = await ledger.db.execute_query(
            "SELECT session_key, title, completed FROM learning_session "
            "WHERE learning_unit_id = type::record('learning_unit', $lid);",
            vars={"lid": clean_lid},
        )
        completed_keys: set[str] = set()
        completed_titles: set[str] = set()
        for row in _extract_rows(existing_session_res):
            if row.get("completed"):
                if row.get("session_key"):
                    completed_keys.add(str(row["session_key"]).strip())
                if row.get("title"):
                    completed_titles.add(str(row["title"]).strip().lower())

        first_video = videos[0] if videos else {}
        await ledger.db.execute_query(
            "UPDATE type::record('learning_unit', $lid) SET "
            "estimated_minutes = $estimated_minutes, "
            "summary = $summary, "
            "lesson_notes = $lesson_notes, "
            "content_markdown = $content_markdown, "
            "chapters = $chapters, "
            "video_resources = $video_resources, "
            "video_url = $video_url, "
            "video_title = $video_title, "
            "deepened_at = type::datetime($deepened_at);",
            vars={
                "lid": clean_lid,
                "estimated_minutes": estimated_minutes,
                "summary": summary,
                "lesson_notes": lesson_notes,
                "content_markdown": deep_dive_markdown,
                "chapters": _chapters_payload(sessions),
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
            clean_ws, clean_lid, {"sessions": sessions}
        ):
            ses_key = str(ses_fields.get("session_key") or "").strip()
            ses_title = str(ses_fields.get("title") or "").strip().lower()
            if ses_key in completed_keys or ses_title in completed_titles:
                ses_fields["completed"] = True
            await persist_record(ledger.db, "learning_session", ses_id, ses_fields)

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

        all_units_res, rag_hits, videos = await asyncio.gather(
            ledger.db.execute_query(
                "SELECT id, title, skill, summary, estimated_minutes, video_resources, "
                "video_url, video_title, "
                "string::len(content_markdown ?? '') AS content_len, "
                "array::len(chapters ?? []) AS session_count "
                "FROM learning_unit WHERE workspace_id = type::record('workspace', $ws);",
                vars={"ws": clean_ws},
            ),
            retrieval_client.search_hybrid(
                workspace_id=clean_ws,
                query=f"{title} {skill}".strip(),
                limit=6,
            ),
            search_youtube_videos(f"{skill} {title} system design deep dive", limit=3),
        )
        existing_units = _extract_rows(all_units_res)
        units_by_id = {_normalize_record_id(row.get("id")): row for row in existing_units}
        existing_titles = {
            str(row.get("title") or "").strip().lower()
            for row in existing_units
            if row.get("title")
        }
        study_plan_overview = [
            (
                f"- id={_normalize_record_id(row.get('id'))} | skill={row.get('skill')} | "
                f"title={row.get('title')} | chars={row.get('content_len', 0)} | "
                f"sessions={row.get('session_count', 0)}"
            )
            for row in existing_units
            if _normalize_record_id(row.get("id")) != clean_lid
        ]

        evidence_snippets = [
            f"- {h.get('title') or 'Evidence'}: {str(h.get('content') or '')[:450]}"
            for h in rag_hits
        ]

        llm_config = json.loads(llm_config_json) if llm_config_json else None
        model = resolve_chat_model_for_role("lesson-writer", llm_config, timeout_s=180.0)
        sem = asyncio.Semaphore(4)
        evidence_block = "\n".join(evidence_snippets[:4]) if evidence_snippets else "None"

        async def _stream_sessions(
            lesson_title: str,
            lesson_skill: str,
            outlines: list[SessionOutlineSpec],
        ) -> list[LessonSessionItem]:
            async def _one(outline: SessionOutlineSpec) -> LessonSessionItem:
                return await _stream_json_model(
                    model,
                    LessonSessionItem,
                    (
                        "You are a Principal Systems Architect and Interview Coach. "
                        "Write one comprehensive Guided Session (1,200-2,400 chars) covering internal mechanics, "
                        "state machines, concrete CLI/config/code traces, production failure modes, and runbook checks."
                    ),
                    (
                        f"Lesson: {lesson_title} (Skill: {lesson_skill})\n"
                        f"Session ID: {outline.session_id}\n"
                        f"Session Title: {outline.title}\n"
                        f"Focus Area: {outline.focus_area}\n"
                        f"Estimated Minutes: {outline.estimated_minutes}\n"
                        f"Workspace Evidence:\n{evidence_block}"
                    ),
                    sem=sem,
                )

            results = await asyncio.gather(*[_one(o) for o in outlines], return_exceptions=True)
            built: list[LessonSessionItem] = []
            for outline, res in zip(outlines, results):
                if isinstance(res, LessonSessionItem):
                    built.append(res)
                else:
                    logger.warning("Session stream failed for %s: %s", outline.session_id, res)
                    built.append(
                        LessonSessionItem(
                            session_id=outline.session_id,
                            title=outline.title,
                            estimated_minutes=outline.estimated_minutes,
                            focus_area=outline.focus_area,
                            content_markdown=(
                                f"### {outline.title}\n\n"
                                f"**Focus:** {outline.focus_area}\n\n"
                                "Review the Lesson Notes and Deep Dive sections for detailed runbooks and invariants."
                            ),
                        )
                    )
            return built

        system_prompt = (
            "You are a Principal Systems Architect and Interview Coach. "
            "Expand and upgrade the requested learning unit beyond its existing summary. "
            "Produce a refreshed `summary`, crisp `lesson_notes` (mental model, invariants, checklist), "
            "a thorough `deep_dive_markdown`, `core_concepts`, and 3 to 5 `session_outlines` "
            "(lightweight outlines; each session body will be streamed separately). "
            "Also review the other existing lessons in the workspace and return: "
            "1) `upgrade_lesson_ids` (0 to 2 exact IDs of existing lessons that are thin, e.g. chars < 1200 or sessions < 3). "
            "2) `new_lesson_specs` (0 to 2 lightweight outlines for missing prerequisites or adjacent topics not covered yet)."
        )
        safe_existing = contain_untrusted_text(existing_deep_dive[:2500], "existing_lesson")
        user_prompt = (
            f"Target Lesson ID: {clean_lid}\n"
            f"Title: {title}\n"
            f"Target Skill: {skill}\n"
            f"Summary: {summary}\n\n"
            f"Existing notes:\n{safe_existing}\n\n"
            f"Other lessons currently in this workspace:\n"
            + ("\n".join(study_plan_overview) if study_plan_overview else "None")
            + "\n\nRetrieved workspace evidence:\n"
            + ("\n".join(evidence_snippets) if evidence_snippets else "None")
        )
        expanded = await _stream_json_model(
            model, DeepenedLessonOutput, system_prompt, user_prompt, sem=sem
        )
        target_sessions = await _stream_sessions(title, skill, expanded.session_outlines)
        deepened_at = datetime.now(UTC).isoformat()

        # Persist target lesson immediately so the UI sees the update right away.
        await WorkflowLearningCommandsMixin._persist_lesson_update(
            ledger,
            clean_ws,
            clean_lid,
            unit,
            estimated_minutes=expanded.estimated_minutes,
            summary=expanded.summary,
            lesson_notes=expanded.lesson_notes,
            deep_dive_markdown=expanded.deep_dive_markdown,
            sessions=target_sessions,
            videos=videos,
            deepened_at=deepened_at,
        )

        async def _stream_lesson_outline(prompt_text: str) -> SingleLessonOutline:
            return await _stream_json_model(
                model,
                SingleLessonOutline,
                (
                    "You are a Principal Systems Architect and Interview Coach. "
                    "Write one focused, production-grade learning unit with `summary`, crisp `lesson_notes`, "
                    "thorough `deep_dive_markdown`, and 3 to 4 `session_outlines`."
                ),
                prompt_text,
                sem=sem,
            )

        async def _upgrade_existing(target_id: str) -> bool:
            target_unit = units_by_id[target_id]
            t_title = str(target_unit.get("title") or "")
            t_skill = str(target_unit.get("skill") or "")
            t_summary = str(target_unit.get("summary") or "")
            outline, patch_videos = await asyncio.gather(
                _stream_lesson_outline(
                    f"Upgrade existing lesson:\nTitle: {t_title}\nSkill: {t_skill}\n"
                    f"Summary: {t_summary}\nEvidence:\n{evidence_block}"
                ),
                asyncio.sleep(0, result=[])
                if target_unit.get("video_resources")
                else search_youtube_videos(f"{t_skill} {t_title} deep dive", limit=2),
            )
            sessions = await _stream_sessions(t_title, t_skill, outline.session_outlines)
            await WorkflowLearningCommandsMixin._persist_lesson_update(
                ledger,
                clean_ws,
                target_id,
                target_unit,
                estimated_minutes=outline.estimated_minutes,
                summary=outline.summary,
                lesson_notes=outline.lesson_notes,
                deep_dive_markdown=outline.deep_dive_markdown,
                sessions=sessions,
                videos=patch_videos,
                deepened_at=deepened_at,
            )
            return True

        async def _create_new(spec: NewLessonSpec, idx: int) -> bool:
            outline, new_videos = await asyncio.gather(
                _stream_lesson_outline(
                    f"Create new lesson:\nTitle: {spec.title}\nSkill: {spec.skill}\n"
                    f"Rationale: {spec.rationale}\nEvidence:\n{evidence_block}"
                ),
                search_youtube_videos(f"{spec.skill} {spec.title} tutorial", limit=2),
            )
            sessions = await _stream_sessions(spec.title, spec.skill, outline.session_outlines)
            rec_id, fields = learning_unit_record(
                clean_ws,
                idx,
                {
                    "skill": spec.skill,
                    "title": spec.title,
                    "prerequisites": spec.prerequisites,
                    "estimated_minutes": outline.estimated_minutes,
                    "summary": outline.summary,
                    "lesson_notes": outline.lesson_notes,
                    "depth_tier": "deep_dive",
                    "deep_dive_markdown": outline.deep_dive_markdown,
                    "sessions": [s.model_dump() for s in sessions],
                    "video_resources": new_videos,
                },
            )
            fields["deepened_at"] = deepened_at
            await persist_record(ledger.db, "learning_unit", rec_id, fields)
            for ses_id, ses_fields in learning_session_records(
                clean_ws, rec_id, {"sessions": sessions}
            ):
                await persist_record(ledger.db, "learning_session", ses_id, ses_fields)
            return True

        tasks: list[Any] = []
        upgrade_ids = [
            _normalize_record_id(raw_id)
            for raw_id in expanded.upgrade_lesson_ids
            if _normalize_record_id(raw_id) in units_by_id
            and _normalize_record_id(raw_id) != clean_lid
        ]
        for tid in upgrade_ids[:2]:
            tasks.append(_upgrade_existing(tid))

        next_idx = _next_unit_index(clean_ws, existing_units)
        for spec in expanded.new_lesson_specs[:2]:
            norm_title = spec.title.strip().lower()
            if not norm_title or norm_title in existing_titles:
                continue
            existing_titles.add(norm_title)
            tasks.append(_create_new(spec, next_idx))
            next_idx += 1

        results = await asyncio.gather(*tasks, return_exceptions=True) if tasks else []
        for res in results:
            if isinstance(res, Exception):
                logger.warning("Follow-up deepen task failed: %s", res)

        logger.info(
            "Background deepen completed for %s (follow_up_tasks=%d)",
            clean_lid,
            len(tasks),
        )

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
