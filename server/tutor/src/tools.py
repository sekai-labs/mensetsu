"""Agentic tools for server/tutor (CV/JD, Hybrid RAG, Notes, Quiz, YouTube, SSRF-safe Web)."""

from __future__ import annotations

import ipaddress
import json
import logging
import os
import re
import socket
from typing import Any
from urllib.parse import quote_plus, urlparse

import httpx

from src.surreal import append_lesson_note

logger = logging.getLogger("mensetsu.tutor.tools")

_YT_INITIAL_DATA_RE = re.compile(
    r"(?:var\s+ytInitialData\s*=|window\[['\"]ytInitialData['\"]\]\s*=)\s*(\{.*?\});\s*</script>",
    re.DOTALL,
)


def _extract_yt_text(node: Any) -> str:
    if isinstance(node, str):
        return node
    if isinstance(node, dict):
        if isinstance(node.get("simpleText"), str):
            return node["simpleText"]
        runs = node.get("runs")
        if isinstance(runs, list):
            return "".join(
                str(r.get("text") or "") for r in runs if isinstance(r, dict)
            ).strip()
    return ""


def _walk_yt_renderers(obj: Any, out: list[dict[str, Any]]) -> None:
    if isinstance(obj, dict):
        if "videoRenderer" in obj and isinstance(obj["videoRenderer"], dict):
            out.append(obj["videoRenderer"])
            return
        for val in obj.values():
            _walk_yt_renderers(val, out)
    elif isinstance(obj, list):
        for item in obj:
            _walk_yt_renderers(item, out)


async def search_youtube_videos(query: str, limit: int = 3) -> list[dict[str, str]]:
    """Keyless public YouTube search returning verified video links."""
    clean_q = " ".join(str(query or "").split()).strip()
    if not clean_q or limit <= 0:
        return []
    url = f"https://www.youtube.com/results?search_query={quote_plus(clean_q)}&hl=en&gl=US"
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
        ),
        "Accept-Language": "en-US,en;q=0.9",
    }
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(6.0), follow_redirects=True) as client:
            resp = await client.get(url, headers=headers)
            if resp.status_code != 200:
                return []
            html = resp.text
    except Exception as exc:
        logger.warning("YouTube search failed: %s", exc)
        return []

    m = _YT_INITIAL_DATA_RE.search(html)
    if not m:
        return []
    try:
        data = json.loads(m.group(1))
    except Exception:
        return []

    renderers: list[dict[str, Any]] = []
    _walk_yt_renderers(data, renderers)
    out: list[dict[str, str]] = []
    seen: set[str] = set()
    for vr in renderers:
        vid = str(vr.get("videoId") or "").strip()
        if not vid or vid in seen:
            continue
        title = _extract_yt_text(vr.get("title")).strip()
        if not title:
            continue
        seen.add(vid)
        out.append(
            {
                "video_id": vid,
                "title": title,
                "url": f"https://www.youtube.com/watch?v={vid}",
                "channel": _extract_yt_text(vr.get("ownerText"))
                or _extract_yt_text(vr.get("longBylineText"))
                or "YouTube",
                "duration": _extract_yt_text(vr.get("lengthText")) or "Video",
            }
        )
        if len(out) >= limit:
            break
    return out


def _is_safe_public_url(raw_url: str) -> bool:
    try:
        parsed = urlparse(raw_url.strip())
    except Exception:
        return False
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        return False
    host = parsed.hostname.lower()
    if host in {"localhost", "127.0.0.1", "::1", "0.0.0.0", "169.254.169.254"}:
        return False
    try:
        infos = socket.getaddrinfo(host, None)
    except OSError:
        return False
    for info in infos:
        ip_str = info[4][0]
        try:
            ip_obj = ipaddress.ip_address(ip_str)
        except ValueError:
            return False
        if (
            ip_obj.is_private
            or ip_obj.is_loopback
            or ip_obj.is_link_local
            or ip_obj.is_reserved
            or ip_obj.is_multicast
        ):
            return False
    return True


async def fetch_public_webpage(url: str) -> str:
    """SSRF-guarded public webpage reader returning plain text snippet."""
    if not _is_safe_public_url(url):
        return "Blocked URL: only public HTTP/HTTPS destinations are permitted."
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(6.0), follow_redirects=False) as client:
            resp = await client.get(url, headers={"User-Agent": "MensetsuTutor/1.0"})
            if resp.status_code >= 400:
                return f"HTTP {resp.status_code} when fetching {url}"
            text = re.sub(r"<[^>]+>", " ", resp.text)
            text = " ".join(text.split())
            return text[:3000]
    except Exception as exc:
        return f"Fetch error: {exc}"


async def search_workspace_rag(workspace_id: str, query: str, limit: int = 6) -> list[dict[str, Any]]:
    """Call mensetsu-retrieval /search-hybrid fail-open."""
    base = os.environ.get("RETRIEVAL_SERVICE_URL", "http://retrieval:8001").rstrip("/")
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(3.0)) as client:
            resp = await client.post(
                f"{base}/search-hybrid",
                json={"workspace_id": workspace_id, "query": query, "limit": limit},
            )
            if resp.status_code == 200:
                items = resp.json().get("results") or []
                return [item for item in items if isinstance(item, dict)]
    except Exception as exc:
        logger.warning("Retrieval /search-hybrid failed: %s", exc)
    return []


AGENT_TOOL_SCHEMAS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "read_candidate_cv_and_jd",
            "description": "Read the candidate's full CV/resume text, parsed profile, and target Job Description.",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_role_fit_and_company",
            "description": "Read match ratio, strengths, study gaps, risks, and company dossier/tech stack.",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_workspace_rag",
            "description": "Search indexed workspace evidence chunks (company engineering posts, JD, CV) via Hybrid RAG.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Semantic + keyword search query."}
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_learning_units",
            "description": "List all study plan lessons, completion states, and notes.",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "append_lesson_notes",
            "description": "Append structured study notes to a specific learning_unit by its ID.",
            "parameters": {
                "type": "object",
                "properties": {
                    "lesson_id": {"type": "string", "description": "Learning unit id (e.g. lu_..._1)."},
                    "note": {"type": "string", "description": "Markdown study note to append."},
                },
                "required": ["lesson_id", "note"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_youtube_videos",
            "description": "Search YouTube (keyless) for engineering deep-dive talks or tutorials.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "YouTube search query."},
                    "limit": {"type": "integer", "default": 3},
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "fetch_public_webpage",
            "description": "Fetch text from a public HTTP/HTTPS engineering blog or docs URL.",
            "parameters": {
                "type": "object",
                "properties": {
                    "url": {"type": "string", "description": "Public HTTP/HTTPS URL."}
                },
                "required": ["url"],
            },
        },
    },
]


async def execute_tool_call(
    name: str,
    args: dict[str, Any],
    *,
    workspace_id: str,
    snapshot: dict[str, Any],
    collected_citations: list[dict[str, str]],
    collected_videos: list[dict[str, str]],
) -> str:
    ws = snapshot.get("workspace") or {}
    profile = snapshot.get("candidate_profile") or {}
    match = snapshot.get("match_analysis") or {}
    company = snapshot.get("company_research") or {}
    units = snapshot.get("learning_units") or []

    if name == "read_candidate_cv_and_jd":
        resume_text = str(ws.get("resume_text") or "").strip()
        jd_text = str(ws.get("job_description") or "").strip()
        return json.dumps(
            {
                "company_name": ws.get("company_name"),
                "role_title": ws.get("role_title"),
                "objective": ws.get("current_objective"),
                "resume_text": resume_text[:8000] if resume_text else "No raw resume_text stored.",
                "candidate_profile": profile,
                "job_description": jd_text[:6000] if jd_text else "No JD stored.",
            },
            default=str,
        )

    if name == "read_role_fit_and_company":
        return json.dumps(
            {
                "match_analysis": match,
                "company_research": company,
            },
            default=str,
        )[:10000]

    if name == "search_workspace_rag":
        query = str(args.get("query") or "")
        hits = await search_workspace_rag(workspace_id, query, limit=6)
        for h in hits:
            collected_citations.append(
                {
                    "id": str(h.get("id") or ""),
                    "title": str(h.get("title") or "Workspace Evidence"),
                    "snippet": str(h.get("content") or "")[:240],
                }
            )
        return json.dumps(hits, default=str)[:8000]

    if name == "read_learning_units":
        return json.dumps(units, default=str)[:8000]

    if name == "append_lesson_notes":
        lid = str(args.get("lesson_id") or "").strip()
        note = str(args.get("note") or "").strip()
        if not lid or not note:
            return "Missing lesson_id or note."
        ok = await append_lesson_note(workspace_id, lid, note)
        return "Saved note to lesson." if ok else "Learning unit not found."

    if name == "search_youtube_videos":
        query = str(args.get("query") or "")
        limit = int(args.get("limit") or 3)
        videos = await search_youtube_videos(query, limit=min(max(limit, 1), 5))
        collected_videos.extend(videos)
        return json.dumps(videos)

    if name == "fetch_public_webpage":
        return await fetch_public_webpage(str(args.get("url") or ""))

    return f"Unknown tool: {name}"
