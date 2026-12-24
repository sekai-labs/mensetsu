"""Shared batching helpers with single-item cache warm-up before parallel fan-out."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable, Sequence
from typing import TypeVar

T = TypeVar("T")
R = TypeVar("R")


async def run_warmed_batches(
    items: Sequence[T],
    worker: Callable[[T], Awaitable[R]],
    *,
    return_exceptions: bool = False,
) -> list[R | BaseException]:
    """Run the first item to warm provider KV cache, then fan out the rest in parallel.

    Preserves input order and handles empty or single-item inputs safely.
    """
    if not items:
        return []

    first_result: R | BaseException
    if return_exceptions:
        try:
            first_result = await worker(items[0])
        except BaseException as exc:
            first_result = exc
    else:
        first_result = await worker(items[0])

    if len(items) == 1:
        return [first_result]

    rest_results = await asyncio.gather(
        *(worker(item) for item in items[1:]),
        return_exceptions=return_exceptions,
    )
    return [first_result, *rest_results]
