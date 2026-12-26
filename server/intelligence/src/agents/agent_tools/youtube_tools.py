"""Keyless YouTube video search helper for lesson enrichment and tutor chat."""

from __future__ import annotations

import json
import logging
import re
from typing import Any
from urllib.parse import quote_plus

import httpx

logger = logging.getLogger("mensetsu.agents.youtube_tools")

_YT_INITIAL_DATA_RE = re.compile(
    r"(?:var\s+ytInitialData\s*=|window\[['\"]ytInitialData['\"]\]\s*=)\s*(\{.*?\});\s*</script>",
    re.DOTALL,
)


def _extract_text(node: Any) -> str:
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


def _walk_video_renderers(obj: Any, out: list[dict[str, Any]]) -> None:
    if isinstance(obj, dict):
        if "videoRenderer" in obj and isinstance(obj["videoRenderer"], dict):
            out.append(obj["videoRenderer"])
            return
        for val in obj.values():
            _walk_video_renderers(val, out)
    elif isinstance(obj, list):
        for item in obj:
            _walk_video_renderers(item, out)


async def search_youtube_videos(
    query: str, limit: int = 3, timeout_s: float = 6.0
) -> list[dict[str, str]]:
    """Search YouTube without an API key via public search results HTML.

    Fails open by returning an empty list on network, HTTP, or parse failures.
    """
    clean_query = " ".join(str(query or "").split()).strip()
    if not clean_query or limit <= 0:
        return []

    url = f"https://www.youtube.com/results?search_query={quote_plus(clean_query)}&hl=en&gl=US"
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
        ),
        "Accept-Language": "en-US,en;q=0.9",
    }
    try:
        async with httpx.AsyncClient(
            timeout=httpx.Timeout(timeout_s), follow_redirects=True
        ) as client:
            resp = await client.get(url, headers=headers)
            if resp.status_code != 200:
                logger.warning("YouTube search returned HTTP %s", resp.status_code)
                return []
            html = resp.text
    except Exception as exc:
        logger.warning("YouTube search request failed: %s", exc)
        return []

    match = _YT_INITIAL_DATA_RE.search(html)
    if not match:
        return []

    try:
        data = json.loads(match.group(1))
    except Exception as exc:
        logger.warning("Failed to parse ytInitialData JSON: %s", exc)
        return []

    renderers: list[dict[str, Any]] = []
    _walk_video_renderers(data, renderers)

    results: list[dict[str, str]] = []
    seen_ids: set[str] = set()
    for vr in renderers:
        vid = str(vr.get("videoId") or "").strip()
        if not vid or vid in seen_ids:
            continue
        title = _extract_text(vr.get("title")).strip()
        if not title:
            continue
        channel = (
            _extract_text(vr.get("ownerText"))
            or _extract_text(vr.get("longBylineText"))
            or "YouTube"
        )
        duration = _extract_text(vr.get("lengthText")) or "Video"
        seen_ids.add(vid)
        results.append(
            {
                "video_id": vid,
                "title": title,
                "url": f"https://www.youtube.com/watch?v={vid}",
                "channel": channel,
                "duration": duration,
            }
        )
        if len(results) >= limit:
            break
    return results
