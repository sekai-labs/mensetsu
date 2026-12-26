"""Tests for prompt cache prefix determinism, cached_tokens extraction, and warmed batching."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest

from src.agents.prompt_builder import (
    build_cache_friendly_user_message,
    extract_cached_tokens,
)
from src.orchestration.common.batching import run_warmed_batches


def test_shared_context_prefix_is_byte_identical_across_batches() -> None:
    shared_payload = {
        "company_name": "Acme Corp",
        "role_title": "Staff Backend Engineer",
        "knowledge_graph_skills": ["Rust", "SurrealDB", "Distributed Systems"],
        "evidence_citations": [{"id": "art_1", "title": "Blog", "snippet": "Uses Tokio."}],
    }
    msg_b1, _ = build_cache_friendly_user_message(
        "Generate 3 system_design questions (batch 1 of 5).",
        input_data={
            **shared_payload,
            "target_category": "system_design",
            "count": 3,
            "batch_part": 1,
            "batches_per_category": 5,
        },
    )
    msg_b2, _ = build_cache_friendly_user_message(
        "Generate 3 behavioral questions (batch 2 of 5).",
        input_data={
            "batch_part": 2,
            "batches_per_category": 5,
            "count": 3,
            "target_category": "behavioral",
            **shared_payload,
            "target_skills": [{"name": "Very long skill description " * 20}],
        },
    )

    prefix_b1 = msg_b1.split("\n\nBatch / Task Context:\n", 1)[0]
    prefix_b2 = msg_b2.split("\n\nBatch / Task Context:\n", 1)[0]
    assert prefix_b1 == prefix_b2
    assert prefix_b1.startswith("Shared Context:\n")


def test_extract_cached_tokens_supports_multiple_provider_shapes() -> None:
    msg_langchain = SimpleNamespace(
        usage_metadata={"input_tokens": 1000, "output_tokens": 50, "input_token_details": {"cache_read": 800}},
        response_metadata={},
    )
    assert extract_cached_tokens(msg_langchain) == 800

    msg_deepseek = SimpleNamespace(
        usage_metadata={},
        response_metadata={"token_usage": {"prompt_cache_hit_tokens": 640}},
    )
    assert extract_cached_tokens(msg_deepseek) == 640

    msg_openai = SimpleNamespace(
        usage_metadata={},
        response_metadata={"token_usage": {"prompt_tokens_details": {"cached_tokens": 512}}},
    )
    assert extract_cached_tokens(msg_openai) == 512

    msg_empty = SimpleNamespace(usage_metadata=None, response_metadata=None)
    assert extract_cached_tokens(msg_empty) == 0


@pytest.mark.asyncio
async def test_run_warmed_batches_edge_cases_and_order() -> None:
    assert await run_warmed_batches([], lambda x: asyncio.sleep(0, result=x)) == []

    async def worker(x: int) -> int:
        if x == 0:
            raise RuntimeError("warmup failed")
        return x * 10

    assert await run_warmed_batches([1], worker) == [10]

    order: list[int] = []

    async def tracked_worker(x: int) -> int:
        order.append(x)
        if x == 0:
            raise RuntimeError("warmup failed")
        return x * 2

    res = await run_warmed_batches([0, 1, 2], tracked_worker, return_exceptions=True)
    assert order[0] == 0
    assert isinstance(res[0], RuntimeError)
    assert res[1:] == [2, 4]
