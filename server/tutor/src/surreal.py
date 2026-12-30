"""Lightweight async SurrealDB HTTP SQL client for server/tutor."""

from __future__ import annotations

import logging
import os
import re
from typing import Any

import httpx

logger = logging.getLogger("mensetsu.tutor.surreal")

_SAFE_ID_RE = re.compile(r"^[A-Za-z0-9_:-]{1,128}$")


def validate_record_id(value: str, label: str = "id") -> str:
    clean = str(value or "").strip()
    if not clean or not _SAFE_ID_RE.match(clean):
        raise ValueError(f"Invalid {label}: {value!r}")
    return clean.split(":", 1)[-1]


def _surreal_http_url() -> str:
    raw = (
        os.environ.get("SURREALDB_HTTP_URL")
        or os.environ.get("SURREALDB_URL")
        or "http://surrealdb:8000"
    ).strip()
    if raw.startswith("ws://"):
        raw = "http://" + raw[5:]
    elif raw.startswith("wss://"):
        raw = "https://" + raw[6:]
    return raw.rstrip("/")


def _extract_rows(payload: Any) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    if isinstance(payload, list):
        for stmt in payload:
            if isinstance(stmt, dict) and isinstance(stmt.get("result"), list):
                for row in stmt["result"]:
                    if isinstance(row, dict):
                        rows.append(dict(row))
    return rows


async def execute_sql(sql: str, vars_dict: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    base_url = _surreal_http_url()
    ns = os.environ.get("SURREALDB_NS", "mensetsu")
    db = os.environ.get("SURREALDB_DB", "production")
    user = os.environ.get("SURREALDB_USER", "root")
    password = os.environ.get("SURREALDB_PASS", "root")

    params = vars_dict or {}
    # SurrealDB HTTP /sql supports LET statements or direct JSON? Using query params via LET prefix
    let_lines = []
    for k, v in params.items():
        if not re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", k):
            raise ValueError(f"Unsafe query var name: {k}")
        import json

        let_lines.append(f"LET ${k} = {json.dumps(v)};")
    full_sql = "\n".join([*let_lines, sql])

    headers = {
        "Surreal-NS": ns,
        "Surreal-DB": db,
        "Accept": "application/json",
    }
    async with httpx.AsyncClient(timeout=httpx.Timeout(8.0)) as client:
        resp = await client.post(
            f"{base_url}/sql",
            content=full_sql,
            headers=headers,
            auth=(user, password),
        )
        if resp.status_code != 200:
            raise RuntimeError(f"SurrealDB HTTP {resp.status_code}: {resp.text[:300]}")
        data = resp.json()
        if isinstance(data, list):
            for idx, statement in enumerate(data):
                if isinstance(statement, dict) and statement.get("status") == "ERR":
                    raise RuntimeError(
                        f"SurrealDB statement {idx} failed: {statement.get('result')}"
                    )
        return _extract_rows(data)


def _record_id(value: Any, table: str) -> str:
    """Extract a bare record id from a SurrealDB value."""
    if isinstance(value, str):
        return value.replace(f"{table}:", "").strip("`").strip()
    if isinstance(value, dict):
        inner = value.get("id")
        if isinstance(inner, str):
            return inner.replace(f"{table}:", "").strip("`").strip()
    return ""


async def load_workspace_snapshot(workspace_id: str, lesson_id: str | None = None) -> dict[str, Any]:
    """Load workspace, CV/resume, JD, match analysis, company dossier, and learning units."""
    clean_ws = validate_record_id(workspace_id, "workspace_id")
    ws_rows = await execute_sql(
        "SELECT id, user_id, company_name, role_title, current_objective FROM "
        "type::record('workspace', $ws);",
        {"ws": clean_ws},
    )
    workspace = dict(ws_rows[0]) if ws_rows else {}

    resume_rows = await execute_sql(
        "SELECT raw_text, candidate_name, summary FROM type::record('resume', $rid) LIMIT 1;",
        {"rid": f"res_{clean_ws}"},
    )
    if resume_rows:
        workspace["resume_text"] = resume_rows[0].get("raw_text") or ""
        workspace["candidate_name"] = resume_rows[0].get("candidate_name") or ""
        workspace["resume_summary"] = resume_rows[0].get("summary") or ""

    jd_rows = await execute_sql(
        "SELECT raw_text, title FROM type::record('job_description', $jd) LIMIT 1;",
        {"jd": f"jd_{clean_ws}"},
    )
    if jd_rows:
        workspace["job_description"] = jd_rows[0].get("raw_text") or ""
        workspace["jd_title"] = jd_rows[0].get("title") or ""

    owner_id = _record_id(workspace.get("user_id"), "user")
    if owner_id:
        profile_rows = await execute_sql(
            "SELECT * FROM candidate_profile WHERE user_id = type::record('user', $uid) LIMIT 1;",
            {"uid": owner_id},
        )
    else:
        profile_rows = []
    candidate_profile = profile_rows[0] if profile_rows else {}

    match_rows = await execute_sql(
        "SELECT overall_match_ratio, strengths, gaps, risks, wording_improvements "
        "FROM match_analysis WHERE workspace_id = type::record('workspace', $ws) "
        "OR workspace_id = $ws LIMIT 1;",
        {"ws": clean_ws},
    )
    match_analysis = match_rows[0] if match_rows else {}

    company_rows = await execute_sql(
        "SELECT company_name, dossier FROM company_research "
        "WHERE workspace_id = type::record('workspace', $ws) OR workspace_id = $ws LIMIT 1;",
        {"ws": clean_ws},
    )
    company_research: dict[str, Any] = {}
    if company_rows:
        raw_company = company_rows[0]
        dossier = raw_company.get("dossier")
        if isinstance(dossier, dict):
            company_research.update(dossier)
        if raw_company.get("company_name"):
            company_research["company_name"] = raw_company["company_name"]

    units_rows = await execute_sql(
        "SELECT id, title, skill, summary, lesson_notes, completed, estimated_minutes, created_at "
        "FROM learning_unit WHERE workspace_id = type::record('workspace', $ws) "
        "OR workspace_id = $ws ORDER BY created_at ASC, id ASC;",
        {"ws": clean_ws},
    )

    active_unit: dict[str, Any] = {}
    if lesson_id:
        clean_lid = validate_record_id(lesson_id, "lesson_id")
        lu_rows = await execute_sql(
            "SELECT * FROM type::record('learning_unit', $lid) "
            "WHERE workspace_id = type::record('workspace', $ws) OR workspace_id = $ws LIMIT 1;",
            {"lid": clean_lid, "ws": clean_ws},
        )
        if lu_rows:
            active_unit = lu_rows[0]
            ses_rows = await execute_sql(
                "SELECT id, session_key, title, focus_area, summary, content_markdown, "
                "estimated_minutes, completed, created_at FROM learning_session "
                "WHERE learning_unit_id = type::record('learning_unit', $lid) "
                "ORDER BY created_at ASC;",
                {"lid": clean_lid},
            )
            if ses_rows:
                active_unit["sessions"] = ses_rows

    return {
        "workspace": workspace,
        "candidate_profile": candidate_profile,
        "match_analysis": match_analysis,
        "company_research": company_research,
        "learning_units": units_rows,
        "active_unit": active_unit,
    }


async def append_lesson_note(workspace_id: str, lesson_id: str, note: str) -> bool:
    clean_ws = validate_record_id(workspace_id, "workspace_id")
    clean_lid = validate_record_id(lesson_id, "lesson_id")
    rows = await execute_sql(
        "SELECT lesson_notes FROM type::record('learning_unit', $lid) "
        "WHERE workspace_id = type::record('workspace', $ws) OR workspace_id = $ws LIMIT 1;",
        {"lid": clean_lid, "ws": clean_ws},
    )
    if not rows:
        return False
    existing = str(rows[0].get("lesson_notes") or "").strip()
    updated = f"{existing}\n\n{note}".strip() if existing else note.strip()
    await execute_sql(
        "UPDATE type::record('learning_unit', $lid) SET lesson_notes = $notes;",
        {"lid": clean_lid, "notes": updated},
    )
    return True
