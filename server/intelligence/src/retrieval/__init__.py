"""Resilient client for the isolated Hybrid RAG retrieval service."""

from .client import RetrievalClient, retrieval_client

__all__ = ["RetrievalClient", "retrieval_client"]
