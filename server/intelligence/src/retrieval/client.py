"""Timeout-bounded, fail-open HTTP client for the isolated Hybrid RAG service.

If ``mensetsu-retrieval`` is unavailable, restarting, or slow, all methods
log a warning and degrade gracefully to ``0`` / ``[]`` so intelligence
workflows never crash or enter retry loops.
"""

from __future__ import annotations

import logging
import os
from typing import Any

import httpx

from src.orchestration.auth import get_internal_token

logger = logging.getLogger("mensetsu.retrieval.client")

DEFAULT_TIMEOUT_S = 2.5


class RetrievalClient:
    """Fail-open HTTP client for ``mensetsu-retrieval``."""

    def __init__(
        self,
        base_url: str | None = None,
        timeout_s: float = DEFAULT_TIMEOUT_S,
    ) -> None:
        self.base_url = (
            base_url or os.environ.get("RETRIEVAL_SERVICE_URL", "http://retrieval:8001")
        ).rstrip("/")
        self.timeout_s = timeout_s

    async def index_chunks(
        self,
        *,
        workspace_id: str,
        text: str,
        run_id: str | None = None,
        source_id: str | None = None,
        artifact_id: str | None = None,
        title: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> int:
        """Index text chunks into the isolated Hybrid RAG store (best-effort)."""
        if not text.strip():
            return 0
        payload = {
            "workspace_id": workspace_id,
            "run_id": run_id,
            "source_id": source_id,
            "artifact_id": artifact_id,
            "title": title,
            "text": text,
            "metadata": metadata,
        }
        try:
            headers = {"Authorization": f"Bearer {get_internal_token()}"}
            async with httpx.AsyncClient(timeout=self.timeout_s) as client:
                resp = await client.post(
                    f"{self.base_url}/index-chunks", json=payload, headers=headers
                )
                resp.raise_for_status()
                data = resp.json()
                return int(data.get("indexed", 0))
        except Exception as exc:
            logger.warning("Retrieval index_chunks degraded cleanly: %s", exc)
            return 0

    async def search_hybrid(
        self,
        *,
        workspace_id: str,
        query: str,
        limit: int = 8,
    ) -> list[dict[str, Any]]:
        """Query BM25 + HNSW hybrid retrieval; returns ``[]`` on any failure."""
        if not query.strip():
            return []
        try:
            headers = {"Authorization": f"Bearer {get_internal_token()}"}
            async with httpx.AsyncClient(timeout=self.timeout_s) as client:
                resp = await client.post(
                    f"{self.base_url}/search-hybrid",
                    json={"workspace_id": workspace_id, "query": query, "limit": limit},
                    headers=headers,
                )
                resp.raise_for_status()
                data = resp.json()
                items = data.get("items", [])
                return items if isinstance(items, list) else []
        except Exception as exc:
            logger.warning("Retrieval search_hybrid degraded cleanly: %s", exc)
            return []


retrieval_client = RetrievalClient()
