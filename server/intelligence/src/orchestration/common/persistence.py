"""Pure record-field builders for SurrealDB domain-entity persistence.

The static and hybrid workflows persist the same domain tables (resume, job
description, sources, company research, claims, match analysis, skills,
relations, learning units, interview questions).  Those literal field maps used
to be duplicated across :mod:`static_outputs` and :mod:`hybrid_support`, which
let the two workflows silently drift.  These builders are the single source of
truth for the *shape* of each record; callers keep ownership of which records
they choose to write and how they call ``persist_record``.

Each ``*_record`` helper returns ``(record_id, fields)``.  All helpers are pure
(no I/O) so they are trivial to unit-test.
"""
from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any, cast
from urllib.parse import urlparse


def to_mapping(value: Any) -> dict[str, Any]:
    """Coerce a dict or Pydantic model to a plain mapping."""
    if isinstance(value, dict):
        return value
    model_dump = getattr(value, "model_dump", None)
    if callable(model_dump):
        return cast(dict[str, Any], model_dump())
    raise TypeError(f"Expected a mapping or pydantic model, got {type(value).__name__}")


def resume_record(ws_id: str, resume_text: str, resume: dict[str, Any] | None) -> dict[str, Any]:
    """Build the persisted resume fields for a workspace.

    Extracted skills supply both the raw list and a flattened name list;
    experience and education are intentionally left empty because they are not
    populated by this pipeline stage.

    Args:
        ws_id: Workspace id owning the record.
        resume_text: Raw resume text stored verbatim.
        resume: Optional parsed resume payload; missing keys yield None or [].

    Returns:
        Field mapping ready for ``persist_record``.
    """
    resume = resume or {}
    extracted = resume.get("extracted_skills", []) or []
    return {
        "workspace_id": ws_id,
        "candidate_name": resume.get("candidate_name"),
        "summary": resume.get("summary"),
        "raw_text": resume_text,
        "parsed_skills": [skill["name"] for skill in extracted],
        "extracted_skills": extracted,
        "experience": [],
        "experience_highlights": resume.get("experience_highlights", []),
        "education": [],
    }


def job_description_record(
    ws_id: str,
    role_title: str,
    job_description: str,
    job: dict[str, Any] | None,
    *,
    strict_role_summary: bool = False,
) -> dict[str, Any]:
    """Build the persisted job description fields for a workspace.

    Requirements are normalized to plain mappings, and their ``skill`` values
    are flattened into ``technical_skills``.

    Args:
        ws_id: Workspace id owning the record.
        role_title: Role title stored as the record title.
        job_description: Raw job description text stored verbatim.
        job: Optional parsed job payload; missing keys yield empty defaults.
        strict_role_summary: When True, ``role_summary`` must exist in ``job``
            and a missing key raises instead of defaulting.

    Returns:
        Field mapping ready for ``persist_record``.

    Raises:
        KeyError: If ``strict_role_summary`` is True and ``job`` lacks
            ``role_summary``.
    """
    job = job or {}
    requirements = [to_mapping(item) for item in job.get("requirements", []) or []]
    if strict_role_summary:
        role_summary = job["role_summary"]
    else:
        role_summary = job.get("role_summary", "")
    return {
        "workspace_id": ws_id,
        "title": role_title,
        "role_summary": role_summary,
        "raw_text": job_description,
        "requirements": requirements,
        "responsibilities": job.get("responsibilities", []),
        "technical_skills": [
            item.get("skill", "") if isinstance(item, dict) else getattr(item, "skill", "")
            for item in requirements
        ],
    }


def source_record(ws_id: str, artifact: Any) -> tuple[str, dict[str, Any]]:
    """Build a web-evidence source record from an artifact's evidence.

    Args:
        ws_id: Workspace id owning the record.
        artifact: Artifact exposing ``id``, ``title``, and ``evidence`` with
            source URL, title, snippet, confidence, and retrieval time.

    Returns:
        Tuple of the derived ``src_<artifact id>`` record id and its fields.
    """
    provenance = artifact.evidence
    record_id = f"src_{artifact.id}"
    fields = {
        "workspace_id": ws_id,
        "url": provenance.source_url,
        "title": provenance.title or artifact.title,
        "domain": urlparse(provenance.source_url).hostname or "",
        "snippet": provenance.snippet,
        "source_type": "web_evidence",
        "confidence": float(provenance.confidence),
        "retrieved_at": provenance.retrieved_at.isoformat(),
        "retrieval_method": "read_source",
        "access_status": "ok",
    }
    return record_id, fields
def company_research_record(
    ws_id: str, company_name: str, company: dict[str, Any]
) -> dict[str, Any]:
    """Build the persisted company research fields for a workspace.

    ``claims`` and ``sources`` are excluded from the dossier because they are
    persisted as separate records.

    Args:
        ws_id: Workspace id owning the record.
        company_name: Company display name.
        company: Parsed company research payload.

    Returns:
        Field mapping ready for ``persist_record``.
    """
    return {
        "workspace_id": ws_id,
        "company_name": company_name,
        "dossier": {
            key: value for key, value in company.items() if key not in {"claims", "sources"}
        },
    }


def claim_record(
    ws_id: str,
    run_id: str,
    index: int,
    claim: Any,
    source: tuple[str, str, str],
) -> tuple[str, dict[str, Any]]:
    """Build a claim record linked to a single source.

    Args:
        ws_id: Workspace id owning the record.
        run_id: Run id whose first eight characters scope the record id.
        index: Zero-based claim position; the record id uses ``index + 1``.
        claim: Claim payload (mapping or Pydantic model) with ``statement``,
            ``category``, and ``confidence``.
        source: ``(source_id, source_url, snippet)`` triple for provenance.

    Returns:
        Tuple of the derived ``clm_<run prefix>_<n>`` record id and its fields.
    """
    claim = to_mapping(claim)
    source_id, source_url, snippet = source
    record_id = f"clm_{run_id[:8]}_{index + 1}"
    fields = {
        "workspace_id": ws_id,
        "statement": claim["statement"],
        "claim_type": claim["category"],
        "confidence": float(claim["confidence"]),
        "evidence_snippet": snippet,
        "source_id": source_id,
        "source_url": source_url,
    }
    return record_id, fields
def match_analysis_record(ws_id: str, match: dict[str, Any]) -> dict[str, Any]:
    """Build the persisted match-analysis fields for a workspace.

    Strength and gap entries are normalized to plain mappings, and wording
    improvements accept both the newer and legacy key names.

    Args:
        ws_id: Workspace id owning the record.
        match: Match payload containing ``overall_match_ratio`` and optional
            strengths, gaps, risks, and wording improvements.

    Returns:
        Field mapping ready for ``persist_record``.
    """
    wording_items: list[dict[str, str]] = []
    for raw_item in match.get("wording_improvements", []):
        item = to_mapping(raw_item)
        original_text = str(
            item.get("original_text")
            or item.get("original_bullet")
            or item.get("original")
            or item.get("before")
            or ""
        ).strip()
        suggested_revision = str(
            item.get("suggested_revision")
            or item.get("improved_bullet")
            or item.get("suggested")
            or item.get("improved")
            or item.get("revision")
            or item.get("after")
            or ""
        ).strip()
        rationale = str(
            item.get("rationale")
            or item.get("reason")
            or item.get("explanation")
            or ""
        ).strip()
        if original_text or suggested_revision or rationale:
            wording_items.append(
                {
                    "original_text": original_text,
                    "suggested_revision": suggested_revision,
                    "rationale": rationale,
                }
            )

    return {
        "workspace_id": ws_id,
        "overall_match_ratio": float(match["overall_match_ratio"]),
        "strengths": [to_mapping(item) for item in match.get("strengths", [])],
        "gaps": [to_mapping(item) for item in match.get("gaps", [])],
        "risks": match.get("risks", []),
        "wording_improvements": wording_items,
    }


def skill_record(ws_id: str, skill: Any) -> tuple[str, dict[str, Any]]:
    """Build a skill record scoped by workspace.

    Args:
        ws_id: Workspace id owning the record.
        skill: Skill payload (mapping or Pydantic model) with name, slug,
            category, candidate_status, and importance.

    Returns:
        Tuple of the derived ``skill_<slug>_<ws prefix>`` record id and fields.
    """
    skill = to_mapping(skill)
    record_id = f"skill_{skill['slug']}_{ws_id[:8]}"
    now_iso = datetime.now(UTC).isoformat()
    fields = {
        "workspace_id": ws_id,
        "name": skill["name"],
        "slug": skill["slug"],
        "category": skill["category"],
        "candidate_status": skill["candidate_status"],
        "importance": skill["importance"],
        "description": str(skill.get("description") or "").strip() or None,
        "created_at": skill.get("created_at") or now_iso,
        "updated_at": now_iso,
    }
    return record_id, fields
def skill_relation_record(ws_id: str, relation: Any) -> tuple[str, dict[str, Any]]:
    """Build a skill-to-skill relation record scoped by workspace.

    Source and target names are normalized to lowercase dash-separated slugs
    for the record id, while the original relation fields are preserved.

    Args:
        ws_id: Workspace id owning the record.
        relation: Relation payload (mapping or Pydantic model) with ``source``
            and ``target`` names.

    Returns:
        Tuple of the derived ``rel_<source>_<target>_<ws prefix>`` record id
        and its fields.
    """
    relation = to_mapping(relation)
    source = relation["source"].lower().replace(" ", "-")
    target = relation["target"].lower().replace(" ", "-")
    record_id = f"rel_{source}_{target}_{ws_id[:8]}"
    return record_id, {"workspace_id": ws_id, **relation}


def learning_unit_record(ws_id: str, index: int, unit: Any) -> tuple[str, dict[str, Any]]:
    """Build a learning unit record, including derived session chapters.

    When sessions are present they are converted into chapters with generated
    ids and duration labels; otherwise ``chapters`` is None.

    Args:
        ws_id: Workspace id owning the record.
        index: Zero-based unit position; the record id uses ``index + 1``.
        unit: Unit payload (mapping or Pydantic model) with skill, title,
            summary, deep-dive markdown, and optional sessions.

    Returns:
        Tuple of the derived ``lu_<ws>_<n>`` record id and its fields.
    """
    unit = to_mapping(unit)
    sessions = unit.get("sessions") or []
    chapters = (
        [
            {
                "id": session.get("session_id") or f"ses_{session_index + 1}",
                "title": session.get("title", ""),
                "timestamp": f"{session.get('estimated_minutes', 15)}m",
                "focus_area": session.get("focus_area", ""),
                "content": session.get("content_markdown") or session.get("content", ""),
                "summary": session.get("focus_area") or session.get("summary", ""),
            }
            for session_index, session in enumerate(sessions)
        ]
        if sessions
        else None
    )
    record_id = f"lu_{ws_id}_{index + 1}"
    video_resources = unit.get("video_resources") or []
    first_video = video_resources[0] if video_resources and isinstance(video_resources[0], dict) else {}
    fields = {
        "workspace_id": ws_id,
        "skill": unit["skill"],
        "title": unit["title"],
        "prerequisites": unit.get("prerequisites", []),
        "estimated_minutes": int(unit.get("estimated_minutes", 60)),
        "summary": unit["summary"],
        "lesson_notes": str(unit.get("lesson_notes") or "").strip() or None,
        "depth_tier": str(unit.get("depth_tier") or "").strip() or None,
        "video_url": unit.get("video_url") or first_video.get("url"),
        "video_title": unit.get("video_title") or first_video.get("title"),
        "video_resources": video_resources or None,
        "content_markdown": unit["deep_dive_markdown"],
        "chapters": chapters,
    }
    return record_id, fields


def learning_session_records(
    ws_id: str, unit_id: str, unit: Any
) -> list[tuple[str, dict[str, Any]]]:
    """Build normalized ``learning_session`` records for one learning unit."""
    unit = to_mapping(unit)
    sessions = unit.get("sessions") or []
    clean_unit = str(unit_id).replace("learning_unit:", "").replace("`", "").strip()
    base_dt = datetime.now(UTC)
    out: list[tuple[str, dict[str, Any]]] = []
    for idx, raw_ses in enumerate(sessions):
        ses = to_mapping(raw_ses)
        session_key = str(ses.get("session_id") or ses.get("id") or f"ses_{idx + 1}").strip()
        rec_id = f"ls_{clean_unit}_{idx + 1}"
        est_min = int(ses.get("estimated_minutes", 15))
        ts_iso = (base_dt + timedelta(milliseconds=idx)).isoformat()
        fields = {
            "workspace_id": ws_id,
            "learning_unit_id": clean_unit,
            "session_key": session_key,
            "title": str(ses.get("title") or f"Session {idx + 1}"),
            "focus_area": str(ses.get("focus_area") or "").strip() or None,
            "summary": str(ses.get("focus_area") or ses.get("summary") or "").strip() or None,
            "content_markdown": str(
                ses.get("content_markdown") or ses.get("content") or ""
            ),
            "estimated_minutes": est_min,
            "duration_label": f"{est_min}m",
            "completed": bool(ses.get("completed", False)),
            "created_at": ts_iso,
            "updated_at": ts_iso,
        }
        out.append((rec_id, fields))
    return out


def interview_question_record(
    ws_id: str,
    index: int,
    question: dict[str, Any],
    *,
    include_id_field: bool = False,
) -> tuple[str, dict[str, Any]]:
    """Build an interview question record with legacy field fallbacks.

    Args:
        ws_id: Workspace id owning the record.
        index: Zero-based question position; used for the generated record id.
        question: Question payload with category, question, and difficulty,
            plus optional rubric/signal fields.
        include_id_field: When True and the payload has an ``id``, copy it into
            the record fields.

    Returns:
        Tuple of the record id (payload ``id`` or ``iq_<ws>_<n>``) and its
        fields.
    """
    record_id = question.get("id") or f"iq_{ws_id}_{index + 1}"
    fields: dict[str, Any] = {
        "workspace_id": ws_id,
        "category": question["category"],
        "question": question["question"],
        "difficulty": question["difficulty"],
        "skills_tested": question.get("skills_tested", []),
        "interviewer_intent": question.get("interviewer_intent", ""),
        "answer_outline": question.get("answer_outline", []),
        "strong_answer_rubric": question.get(
            "strong_answer_rubric", question.get("expected_signals", [])
        ),
        "common_weaknesses": question.get(
            "common_weaknesses", question.get("pitfalls", [])
        ),
        "follow_up_questions": question.get(
            "follow_up_questions", question.get("follow_ups", [])
        ),
    }
    if include_id_field and "id" in question:
        fields["id"] = question["id"]
    return record_id, fields
