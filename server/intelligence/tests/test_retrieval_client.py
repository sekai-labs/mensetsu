"""Tests verifying fail-open graceful degradation of the isolated retrieval client."""

from __future__ import annotations

import pytest

from src.retrieval.client import RetrievalClient


@pytest.mark.asyncio
async def test_retrieval_client_degrades_gracefully_when_service_unreachable() -> None:
    client = RetrievalClient(base_url="http://127.0.0.1:59999", timeout_s=0.3)
    indexed = await client.index_chunks(
        workspace_id="ws_1",
        text="Rust tokio SurrealDB evidence snippet.",
        artifact_id="art_1",
    )
    assert indexed == 0

    hits = await client.search_hybrid(workspace_id="ws_1", query="Rust tokio")
    assert hits == []
