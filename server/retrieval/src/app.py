"""Isolated Hybrid RAG microservice combining SurrealDB BM25 and local ONNX embeddings."""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import os
from contextlib import asynccontextmanager
from typing import Any

import httpx
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

EMBED_MODEL = os.environ.get("EMBEDDING_MODEL", "BAAI/bge-small-en-v1.5")
SURREAL_ENDPOINT = os.environ.get("SURREAL_ENDPOINT", "http://surrealdb:8000").rstrip("/")
SURREAL_USER = os.environ.get("SURREAL_USER", "root")
SURREAL_PASS = os.environ.get("SURREAL_PASS", "root")
SURREAL_NS = os.environ.get("SURREAL_NS", "mensetsu")
SURREAL_DB = os.environ.get("SURREAL_DB", "production")

_embedder: Any = None


def get_embedder():
    """Lazily initialize the local CPU ONNX embedding model."""
    global _embedder
    if _embedder is None:
        from fastembed import TextEmbedding

        _embedder = TextEmbedding(model_name=EMBED_MODEL)
    return _embedder


async def embed_texts(texts: list[str]) -> list[list[float]]:
    """Compute normalized float embeddings locally using ONNX (zero LLM API calls)."""
    if not texts:
        return []
    loop = asyncio.get_running_loop()
    model = get_embedder()
    vectors = await loop.run_in_executor(None, lambda: list(model.embed(texts)))
    return [[float(v) for v in vec] for vec in vectors]


def chunk_text(text: str, max_chars: int = 900, overlap: int = 120) -> list[str]:
    """Split text into overlapping chunks without breaking short inputs."""
    clean = " ".join((text or "").split())
    if not clean:
        return []
    if len(clean) <= max_chars:
        return [clean]
    chunks: list[str] = []
    start = 0
    step = max(1, max_chars - overlap)
    while start < len(clean):
        end = min(len(clean), start + max_chars)
        chunks.append(clean[start:end].strip())
        if end >= len(clean):
            break
        start += step
    return [c for c in chunks if c]


def rrf_fuse(
    bm25_hits: list[dict[str, Any]],
    vector_hits: list[dict[str, Any]],
    *,
    k: int = 60,
    limit: int = 8,
) -> list[dict[str, Any]]:
    """Merge BM25 and HNSW vector hits using Reciprocal Rank Fusion."""
    scores: dict[str, float] = {}
    records: dict[str, dict[str, Any]] = {}

    for rank, item in enumerate(bm25_hits, start=1):
        cid = str(item.get("id", ""))
        if not cid:
            continue
        scores[cid] = scores.get(cid, 0.0) + (1.0 / (k + rank))
        records.setdefault(cid, dict(item))

    for rank, item in enumerate(vector_hits, start=1):
        cid = str(item.get("id", ""))
        if not cid:
            continue
        scores[cid] = scores.get(cid, 0.0) + (1.0 / (k + rank))
        records.setdefault(cid, dict(item))

    ranked = sorted(scores.items(), key=lambda pair: pair[1], reverse=True)[:limit]
    results: list[dict[str, Any]] = []
    for cid, score in ranked:
        rec = dict(records[cid])
        rec["rrf_score"] = round(score, 6)
        results.append(rec)
    return results


async def surreal_sql(sql: str, vars_payload: dict[str, Any] | None = None) -> list[Any]:
    """Execute SurrealQL over HTTP with basic auth and SurrealDB v2/v3 NS/DB headers."""
    bindings: list[str] = []
    if vars_payload:
        for key, val in vars_payload.items():
            if not key.isidentifier():
                raise ValueError(f"Invalid SurrealQL variable name: {key!r}")
            bindings.append(f"LET ${key} = {json.dumps(val)};")
    full_sql = "\n".join([*bindings, sql]) if bindings else sql

    async with httpx.AsyncClient(timeout=10.0) as client:
        resp = await client.post(
            f"{SURREAL_ENDPOINT}/sql",
            content=full_sql,
            headers={
                "Accept": "application/json",
                "Surreal-NS": SURREAL_NS,
                "Surreal-DB": SURREAL_DB,
                "Content-Type": "text/plain",
            },
            auth=(SURREAL_USER, SURREAL_PASS),
        )
        resp.raise_for_status()
        data = resp.json()
        if not isinstance(data, list):
            raise TypeError(f"Unexpected SurrealDB response: {type(data).__name__}")
        for idx, stmt in enumerate(data):
            if isinstance(stmt, dict) and stmt.get("status") == "ERR":
                raise RuntimeError(f"SurrealDB statement {idx} failed: {stmt.get('result')}")
        return data[len(bindings) :]


class EmbedRequest(BaseModel):
    texts: list[str] = Field(min_length=1, max_length=64)


class IndexChunksRequest(BaseModel):
    workspace_id: str
    run_id: str | None = None
    source_id: str | None = None
    artifact_id: str | None = None
    title: str | None = None
    text: str
    metadata: dict[str, Any] | None = None


class SearchHybridRequest(BaseModel):
    workspace_id: str
    query: str = Field(min_length=1)
    limit: int = Field(default=8, ge=1, le=30)


logger = logging.getLogger("mensetsu.retrieval")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Auto-download and warm up the local ONNX embedding model at startup."""
    loop = asyncio.get_running_loop()
    try:
        logger.info("Warming up local ONNX embedding model %s...", EMBED_MODEL)
        await loop.run_in_executor(None, get_embedder)
        logger.info("Local ONNX embedding model ready.")
    except (OSError, RuntimeError, ValueError) as exc:
        logger.warning("Startup ONNX model warm-up deferred: %s", exc)
    yield


app = FastAPI(
    title="Mensetsu Isolated Hybrid Retrieval Service",
    version="0.1.0",
    lifespan=lifespan,
)


@app.get("/health")
async def health() -> dict[str, str]:
    """Return service liveness and configured local embedding model."""
    return {"status": "ok", "model": EMBED_MODEL}


@app.post("/embed")
async def embed_endpoint(req: EmbedRequest) -> dict[str, Any]:
    """Generate local ONNX embeddings without calling external LLM APIs."""
    vectors = await embed_texts(req.texts)
    return {"model": EMBED_MODEL, "embeddings": vectors}


@app.post("/index-chunks")
async def index_chunks(req: IndexChunksRequest) -> dict[str, Any]:
    """Chunk, embed locally, and upsert evidence chunks into SurrealDB."""
    chunks = chunk_text(req.text)
    if not chunks:
        return {"indexed": 0}
    vectors = await embed_texts(chunks)
    indexed = 0
    for idx, (chunk, vec) in enumerate(zip(chunks, vectors)):
        digest = hashlib.sha256(
            f"{req.workspace_id}:{req.artifact_id or req.source_id or ''}:{idx}:{chunk[:80]}".encode()
        ).hexdigest()[:24]
        chunk_id = f"chk_{digest}"
        sql = (
            f"UPSERT type::record('evidence_chunk', '{chunk_id}') SET "
            f"workspace_id = $workspace_id, run_id = $run_id, source_id = $source_id, "
            f"artifact_id = $artifact_id, title = $title, content = $content, "
            f"embedding = {vec}, metadata = $metadata;"
        )
        await surreal_sql(
            sql,
            {
                "workspace_id": req.workspace_id,
                "run_id": req.run_id or "",
                "source_id": req.source_id or "",
                "artifact_id": req.artifact_id or "",
                "title": req.title or "",
                "content": chunk,
                "metadata": req.metadata or {},
            },
        )
        indexed += 1
    return {"indexed": indexed}


@app.post("/search-hybrid")
async def search_hybrid(req: SearchHybridRequest) -> dict[str, Any]:
    """Run BM25 full-text + HNSW vector search and fuse with RRF."""
    try:
        vectors = await embed_texts([req.query])
    except (OSError, RuntimeError, ValueError) as exc:
        raise HTTPException(status_code=503, detail=f"Embedding failed: {exc}") from exc

    q_vec = vectors[0]
    fetch_k = min(30, req.limit * 2)

    bm25_sql = (
        f"SELECT id, workspace_id, source_id, artifact_id, title, content, "
        f"search::score(0) AS bm25_score FROM evidence_chunk "
        f"WHERE workspace_id = $workspace_id AND content @0@ $query "
        f"ORDER BY bm25_score DESC LIMIT {fetch_k};"
    )
    vec_sql = (
        f"SELECT id, workspace_id, source_id, artifact_id, title, content, "
        f"vector::similarity::cosine(embedding, {q_vec}) AS vec_score FROM evidence_chunk "
        f"WHERE workspace_id = $workspace_id "
        f"ORDER BY vec_score DESC LIMIT {fetch_k};"
    )

    bm25_res, vec_res = await asyncio.gather(
        surreal_sql(bm25_sql, {"workspace_id": req.workspace_id, "query": req.query}),
        surreal_sql(vec_sql, {"workspace_id": req.workspace_id}),
    )

    bm25_raw = bm25_res[0].get("result", []) if bm25_res and isinstance(bm25_res[0], dict) else []
    vec_raw = vec_res[0].get("result", []) if vec_res and isinstance(vec_res[0], dict) else []
    bm25_hits = [item for item in bm25_raw if isinstance(item, dict)] if isinstance(bm25_raw, list) else []
    vec_hits = [item for item in vec_raw if isinstance(item, dict)] if isinstance(vec_raw, list) else []
    fused = rrf_fuse(bm25_hits, vec_hits, limit=req.limit)
    return {"items": fused, "bm25_count": len(bm25_hits), "vector_count": len(vec_hits)}
