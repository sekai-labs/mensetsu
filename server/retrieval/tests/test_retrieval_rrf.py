"""Unit tests for chunking and RRF fusion in the isolated retrieval service."""

from src.app import chunk_text, rrf_fuse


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
