"""Unit tests for chunking, RRF fusion, and SQL binding in the retrieval service."""

from __future__ import annotations

import asyncio
from typing import Any, Self

import src.app as app_module
from src.app import _build_sql, chunk_text, rrf_fuse


class _FakeResponse:
    def __init__(self, data: list[Any]) -> None:
        self._data = data

    def raise_for_status(self) -> None:
        return None

    def json(self) -> list[Any]:
        return self._data


def _install_fake_surreal(
    monkeypatch: Any, *, statements_per_request: list[int]
) -> tuple[list[str], list[int]]:
    """Patch httpx.AsyncClient with a fake recording bodies and client creations."""
    bodies: list[str] = []
    clients_created: list[int] = []

    class FakeClient:
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            clients_created.append(1)

        async def __aenter__(self) -> Self:
            return self

        async def __aexit__(self, *exc: object) -> bool:
            return False

        async def post(
            self,
            url: str,
            *,
            content: str,
            headers: dict[str, str],
            auth: tuple[str, str],
        ) -> _FakeResponse:
            bodies.append(content)
            count = statements_per_request.pop(0) if statements_per_request else 1
            return _FakeResponse([{"status": "OK", "result": None}] * count)

    monkeypatch.setattr(app_module.httpx, "AsyncClient", FakeClient)
    return bodies, clients_created


def test_chunk_text_handles_empty_short_and_overlapping() -> None:
    assert chunk_text("   ") == []
    assert chunk_text("short evidence") == ["short evidence"]
    long_text = "word " * 300
    chunks = chunk_text(long_text, max_chars=200, overlap=40)
    assert len(chunks) > 1
    assert all(len(c) <= 200 for c in chunks)


def test_rrf_fuse_merges_and_prioritizes_dual_hits() -> None:
    bm25 = [
        {"id": "c1", "content": "Rust tokio runtime"},
        {"id": "c2", "content": "SurrealDB graph"},
    ]
    vec = [
        {"id": "c2", "content": "SurrealDB graph"},
        {"id": "c3", "content": "Async actor pattern"},
    ]
    fused = rrf_fuse(bm25, vec, limit=3)
    assert fused[0]["id"] == "c2"
    assert {item["id"] for item in fused} == {"c1", "c2", "c3"}


def test_build_sql_binds_vectors_as_json_params() -> None:
    body, count = _build_sql(
        "SELECT * FROM evidence_chunk WHERE embedding = $embedding;",
        {"embedding": [0.5, -0.25], "metadata": {"a": 1}},
    )
    assert count == 2
    assert body.splitlines() == [
        "LET $embedding = [0.5, -0.25];",
        'LET $metadata = {"a": 1};',
        "SELECT * FROM evidence_chunk WHERE embedding = $embedding;",
    ]


def test_index_chunks_reuses_one_client_and_binds_embeddings(monkeypatch) -> None:
    async def fake_embed(texts: list[str]) -> list[list[float]]:
        return [[0.125, -0.5, 0.75] for _ in texts]

    monkeypatch.setattr(app_module, "embed_texts", fake_embed)

    text = "word " * 500
    chunk_count = len(chunk_text(text))
    assert chunk_count > 1
    # Each upsert binds 8 variables (7 fields + embedding) plus the UPSERT statement.
    bodies, clients_created = _install_fake_surreal(
        monkeypatch, statements_per_request=[9] * chunk_count
    )

    result = asyncio.run(
        app_module.index_chunks(
            app_module.IndexChunksRequest(workspace_id="ws_1", text=text)
        )
    )

    assert result == {"indexed": chunk_count}
    assert len(clients_created) == 1
    assert len(bodies) == chunk_count
    for body in bodies:
        lines = body.splitlines()
        assert "LET $embedding = [0.125, -0.5, 0.75];" in lines
        assert "embedding = $embedding" in lines[-1]
        assert "0.125" not in lines[-1]


def test_search_hybrid_binds_query_vector(monkeypatch) -> None:
    async def fake_embed(texts: list[str]) -> list[list[float]]:
        return [[0.25, 0.5, -0.75] for _ in texts]

    monkeypatch.setattr(app_module, "embed_texts", fake_embed)
    # BM25 binds 2 vars, vector query binds 2 vars; each request returns 3 statements.
    bodies, clients_created = _install_fake_surreal(
        monkeypatch, statements_per_request=[3, 3]
    )

    result = asyncio.run(
        app_module.search_hybrid(
            app_module.SearchHybridRequest(workspace_id="ws_1", query="rust tokio")
        )
    )

    assert result == {"items": [], "bm25_count": 0, "vector_count": 0}
    assert len(clients_created) == 1
    vec_body = next(body for body in bodies if "$query_vec" in body)
    assert "LET $query_vec = [0.25, 0.5, -0.75];" in vec_body
    assert "cosine(embedding, $query_vec)" in vec_body
    assert "0.25" not in vec_body.splitlines()[-1]
