import asyncio
import logging
import os
import time
from collections import OrderedDict, defaultdict, deque
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Literal

import httpx

from src.fetcher.ssrf_client import validate_url_for_ssrf

logger = logging.getLogger("mensetsu.search")

SEARCH_CACHE_MAX_ENTRIES = 256
SEARCH_HISTORY_MAX_ENTRIES = 200


@dataclass
class SearchResult:
    title: str
    url: str
    snippet: str
    provider: str
    query: str = ""
    score: float | None = None
    published_date: str | None = None
    discovery_timestamp: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class TokenBucketRateLimiter:
    def __init__(self, rate: float = 1.0, burst: float = 2.0):
        """Create a token bucket starting full.

        Args:
            rate: Tokens replenished per second.
            burst: Bucket capacity, i.e. maximum burst of acquisitions.
        """
        self.rate = rate
        self.capacity = burst
        self.tokens = burst
        self.last_time = time.monotonic()
        self._lock = asyncio.Lock()

    async def acquire(self) -> None:
        """Wait until a token is available, then consume one.

        Refills tokens based on elapsed monotonic time and sleeps for the
        shortfall when the bucket is empty. Concurrent callers are serialized
        by an internal lock so the wait is not oversubscribed.
        """
        async with self._lock:
            now = time.monotonic()
            elapsed = now - self.last_time
            self.last_time = now
            self.tokens = min(self.capacity, self.tokens + elapsed * self.rate)
            if self.tokens < 1.0:
                wait_time = (1.0 - self.tokens) / self.rate
                await asyncio.sleep(wait_time)
                self.tokens = 0.0
                self.last_time = time.monotonic()
            else:
                self.tokens -= 1.0


_PROVIDER_LIMITERS: dict[str, TokenBucketRateLimiter] = defaultdict(
    lambda: TokenBucketRateLimiter(rate=0.5, burst=1.0)
)


def _provider_score(raw: Any) -> float | None:
    """Coerce a provider-supplied score to float, tolerating junk.

    Args:
        raw: Value from a search API response; may be missing or malformed.

    Returns:
        The score as a float, or ``None`` when absent or non-numeric.
    """
    try:
        return float(raw) if raw is not None else None
    except (TypeError, ValueError):
        return None


class AgentSearchEngine:
    def __init__(self, timeout: float = 12.0):
        """Configure provider credentials, caching, and search history.

        Provider API keys and the SearXNG base URL are read from the
        environment at construction time; only configured providers are
        attempted. Cached results persist for the life of the instance.

        Args:
            timeout: HTTP timeout in seconds for provider requests.
        """
        self.timeout = timeout
        self.tavily_api_key = os.environ.get("TAVILY_API_KEY")
        self.brave_api_key = os.environ.get("BRAVE_API_KEY")
        self.serpapi_api_key = os.environ.get("SERPAPI_API_KEY")
        self.searxng_url = os.environ.get("SEARXNG_URL")
        self.history: deque[dict[str, Any]] = deque(maxlen=SEARCH_HISTORY_MAX_ENTRIES)
        self._cache: OrderedDict[str, list[SearchResult]] = OrderedDict()
        self.last_search_blocked: bool = False

    async def search(
        self,
        query: str,
        limit: int = 5,
        search_depth: Literal["basic", "advanced"] = "advanced",
    ) -> list[SearchResult]:
        """Alias for :meth:`search_web` kept for the agent tool interface.

        Args:
            query: Natural-language search query.
            limit: Maximum number of results to return.
            search_depth: Tavily depth hint; ignored by other providers.

        Returns:
            Deduplicated search results, possibly empty.
        """
        return await self.search_web(query, limit=limit, search_depth=search_depth)

    async def search_web(
        self,
        query: str,
        limit: int = 5,
        search_depth: Literal["basic", "advanced"] = "advanced",
    ) -> list[SearchResult]:
        """Search configured providers in fallback order and cache the result.

        Providers are tried sequentially (SearXNG, Tavily, Brave, SerpAPI)
        until one returns results; each call is rate limited. Successful
        results are normalized and deduplicated by URL, and every attempt is
        recorded in ``history``. Identical query/limit pairs are served from
        cache.

        Args:
            query: Natural-language search query; whitespace-only returns [].
            limit: Maximum number of results per provider.
            search_depth: Tavily ``search_depth`` value ("basic"/"advanced").

        Returns:
            Deduplicated results for the first provider that succeeded, or an
            empty list when none did.
        """
        clean_q = query.strip()
        if not clean_q:
            return []

        cache_key = f"web:{clean_q}:{limit}"
        cached_results = self._cache.get(cache_key)
        if cached_results is not None:
            self._cache.move_to_end(cache_key)
            return cached_results

        start_time = time.time()
        results: list[SearchResult] = []
        provider_used = "none"
        attempted_count = 0
        blocked_count = 0

        providers = [
            ("searxng", self.searxng_url, lambda: self._search_searxng(clean_q, limit)),
            (
                "tavily",
                self.tavily_api_key,
                lambda: self._search_tavily(clean_q, limit, search_depth),
            ),
            ("brave", self.brave_api_key, lambda: self._search_brave(clean_q, limit)),
            ("serpapi", self.serpapi_api_key, lambda: self._search_serpapi(clean_q, limit)),
        ]
        for name, configured, call in providers:
            if results or not configured:
                continue
            attempted_count += 1
            try:
                await _PROVIDER_LIMITERS[name].acquire()
                found = await call()
            except Exception as e:
                blocked_count += 1
                logger.warning(
                    f"provider blocked: {name} failed for '{clean_q}': {e}. Falling back."
                )
                continue
            if found is None:
                blocked_count += 1
            elif found:
                results = found
                provider_used = name

        self.last_search_blocked = attempted_count == 0 or blocked_count >= attempted_count
        deduped = self._deduplicate_results(results, query=clean_q)
        self.history.append(
            {
                "query": clean_q,
                "provider": provider_used,
                "results_count": len(deduped),
                "duration_seconds": round(time.time() - start_time, 3),
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
        )
        self._cache[cache_key] = deduped
        self._cache.move_to_end(cache_key)
        while len(self._cache) > SEARCH_CACHE_MAX_ENTRIES:
            self._cache.popitem(last=False)
        return deduped

    def _deduplicate_results(
        self, results: list[SearchResult], query: str
    ) -> list[SearchResult]:
        """Drop invalid and duplicate results and stamp them with the query.

        URLs are normalized by stripping fragments and trailing slashes;
        non-string titles and snippets are coerced to empty strings. Results
        with empty URLs are discarded.

        Args:
            results: Provider results to clean; mutated in place.
            query: Query string recorded on each surviving result.

        Returns:
            The unique results in input order.
        """
        seen_urls = set()
        cleaned: list[SearchResult] = []

        for result in results:
            if not isinstance(result.url, str) or not result.url:
                continue
            normalized_url = result.url.split("#", 1)[0].rstrip("/")
            if not normalized_url or normalized_url in seen_urls:
                continue

            if not isinstance(result.title, str):
                result.title = ""
            if not isinstance(result.snippet, str):
                result.snippet = ""

            seen_urls.add(normalized_url)
            result.query = query
            cleaned.append(result)

        return cleaned

    async def _search_tavily(self, query: str, limit: int, depth: str) -> list[SearchResult]:
        """Query the Tavily search API and map its response to results.

        Args:
            query: Search query text.
            limit: Maximum results requested.
            depth: Tavily search depth ("basic" or "advanced").

        Returns:
            Results whose URLs pass SSRF validation; unsafe ones are skipped.

        Raises:
            httpx.HTTPError: If the request fails or returns an error status.
        """
        url = "https://api.tavily.com/search"
        payload = {
            "api_key": self.tavily_api_key,
            "query": query,
            "search_depth": depth,
            "max_results": limit,
            "include_answer": False,
        }
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            resp = await client.post(url, json=payload)
            resp.raise_for_status()
            data = resp.json()
            out = []
            for item in data.get("results", []):
                u = item.get("url", "")
                try:
                    await validate_url_for_ssrf(u)
                except Exception:
                    continue
                out.append(
                    SearchResult(
                        title=item.get("title", ""),
                        url=u,
                        snippet=item.get("content", ""),
                        provider="tavily",
                        query=query,
                        score=_provider_score(item.get("score")),
                        published_date=item.get("published_date"),
                    )
                )
            return out

    async def _search_brave(self, query: str, limit: int) -> list[SearchResult]:
        """Query the Brave web search API and map its response to results.

        Args:
            query: Search query text.
            limit: Maximum results requested.

        Returns:
            Results whose URLs pass SSRF validation; unsafe ones are skipped.

        Raises:
            httpx.HTTPError: If the request fails or returns an error status.
        """
        url = "https://api.search.brave.com/res/v1/web/search"
        headers = {
            "Accept": "application/json",
            "X-Subscription-Token": self.brave_api_key or "",
        }
        params = {"q": query, "count": limit}
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            resp = await client.get(url, headers=headers, params=params)
            resp.raise_for_status()
            data = resp.json()
            out = []
            for item in data.get("web", {}).get("results", [])[:limit]:
                u = item.get("url", "")
                try:
                    await validate_url_for_ssrf(u)
                except Exception:
                    continue
                out.append(
                    SearchResult(
                        title=item.get("title", ""),
                        url=u,
                        snippet=item.get("description", ""),
                        provider="brave",
                        query=query,
                        score=None,
                        published_date=item.get("page_age"),
                    )
                )
            return out

    async def _search_serpapi(self, query: str, limit: int) -> list[SearchResult]:
        """Query SerpAPI's Google engine and map organic results to results.

        Args:
            query: Search query text.
            limit: Maximum results requested.

        Returns:
            Results whose URLs pass SSRF validation; unsafe ones are skipped.

        Raises:
            httpx.HTTPError: If the request fails or returns an error status.
        """
        url = "https://serpapi.com/search.json"
        params = {
            "engine": "google",
            "q": query,
            "api_key": self.serpapi_api_key,
            "num": limit,
        }
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            resp = await client.get(url, params=params)
            resp.raise_for_status()
            data = resp.json()
            out = []
            for item in data.get("organic_results", [])[:limit]:
                u = item.get("link", "")
                try:
                    await validate_url_for_ssrf(u)
                except Exception:
                    continue
                out.append(
                    SearchResult(
                        title=item.get("title", ""),
                        url=u,
                        snippet=item.get("snippet", ""),
                        provider="serpapi",
                        query=query,
                        score=None,
                        published_date=item.get("date"),
                    )
                )
            return out

    async def _search_searxng(self, query: str, limit: int) -> list[SearchResult] | None:
        """Query the configured SearXNG instance and map its results.

        Args:
            query: Search query text.
            limit: Maximum results requested.

        Returns:
            Results whose URLs pass SSRF validation, or ``None`` when the
            instance reports throttling, upstream engine failure, or any HTTP
            error status (signalling the caller to fall back).
        """
        if not self.searxng_url:
            return None
        url = f"{self.searxng_url.rstrip('/')}/search"
        params = {"q": query, "format": "json"}
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            resp = await client.get(url, params=params)
            if resp.status_code in (202, 403, 429) or resp.status_code >= 400:
                logger.warning(f"provider blocked: searxng returned status {resp.status_code}")
                return None
            data = resp.json()
            raw_results = data.get("results", [])
            if not raw_results and data.get("unresponsive_engines"):
                logger.warning(
                    f"provider blocked: searxng upstream engines unresponsive {data.get('unresponsive_engines')}"
                )
                return None
            out = []
            for item in raw_results[:limit]:
                u = item.get("url", "")
                try:
                    await validate_url_for_ssrf(u)
                except Exception:
                    continue
                out.append(
                    SearchResult(
                        title=item.get("title", ""),
                        url=u,
                        snippet=item.get("content", ""),
                        provider="searxng",
                        query=query,
                        score=_provider_score(item.get("score")),
                        published_date=item.get("publishedDate"),
                    )
                )
            return out
