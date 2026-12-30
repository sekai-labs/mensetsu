import gzip
import socket
import zlib
from unittest.mock import AsyncMock

import httpx
import pytest

import src.fetcher.reader as reader_module
import src.fetcher.search_engine as search_engine_module
import src.fetcher.ssrf_client as ssrf_module
from src.fetcher.reader import MarkdownReader, SafeReaderFetcher
from src.fetcher.search_engine import (
    AgentSearchEngine,
    SearchResult,
    TokenBucketRateLimiter,
    _provider_score,
)
from src.fetcher.ssrf_client import (
    PlaceholderDomainError,
    ResponseTooLargeError,
    SafeResearchFetcher,
    SSRFSecurityError,
    _LimitedContentDecoder,
    _normalize_hostname,
    _PinnedNetworkBackend,
    fetch_limited_response,
    pinned_async_client,
    reject_placeholder_domain,
    resolve_public_addresses,
    validate_url_for_ssrf,
)


def _clear_search_env(monkeypatch):
    for env_key in ("TAVILY_API_KEY", "BRAVE_API_KEY", "SERPAPI_API_KEY", "SEARXNG_URL"):
        monkeypatch.delenv(env_key, raising=False)


def _disable_rate_limiters(monkeypatch):
    class InstantLimiter:
        async def acquire(self):
            return None

    monkeypatch.setattr(
        search_engine_module,
        "_PROVIDER_LIMITERS",
        {
            "searxng": InstantLimiter(),
            "tavily": InstantLimiter(),
            "brave": InstantLimiter(),
            "serpapi": InstantLimiter(),
        },
    )


class FakeAsyncClient:
    def __init__(self, responses, calls):
        self._responses = responses
        self._calls = calls

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False

    async def post(self, url, **kwargs):
        self._calls.append(("POST", url, kwargs))
        item = self._responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    async def get(self, url, **kwargs):
        self._calls.append(("GET", url, kwargs))
        item = self._responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def _make_response(status_code: int, payload=None, url: str = "https://provider.test/search"):
    request = httpx.Request("GET", url)
    if payload is None:
        return httpx.Response(status_code, request=request)
    return httpx.Response(status_code, json=payload, request=request)


@pytest.mark.asyncio
async def test_token_bucket_rate_limiter_refills_and_sleeps_when_empty(monkeypatch):
    clock = [100.0]
    sleeps = []

    def fake_monotonic():
        return clock[0]

    async def fake_sleep(seconds):
        sleeps.append(seconds)
        clock[0] += seconds

    monkeypatch.setattr(search_engine_module.time, "monotonic", fake_monotonic)
    monkeypatch.setattr(search_engine_module.asyncio, "sleep", fake_sleep)

    limiter = TokenBucketRateLimiter(rate=2.0, burst=1.0)
    await limiter.acquire()
    assert sleeps == []
    assert limiter.tokens == 0.0

    clock[0] += 0.25
    await limiter.acquire()
    assert sleeps == [pytest.approx(0.25)]
    assert limiter.tokens == 0.0

    clock[0] += 10.0
    await limiter.acquire()
    assert len(sleeps) == 1
    assert limiter.tokens == 0.0


def test_provider_score_coerces_valid_and_rejects_malformed_values():
    assert _provider_score(None) is None
    assert _provider_score(0.75) == 0.75
    assert _provider_score("0.9") == 0.9
    assert _provider_score("not-a-number") is None
    assert _provider_score(object()) is None


@pytest.mark.asyncio
async def test_search_engine_blank_query_and_no_configured_providers(monkeypatch):
    _clear_search_env(monkeypatch)
    engine = AgentSearchEngine()

    assert await engine.search("   ") == []
    assert list(engine.history) == []

    results = await engine.search_web("distributed systems", limit=3)
    assert results == []
    assert engine.last_search_blocked is True
    assert len(engine.history) == 1
    assert engine.history[0]["provider"] == "none"

    cached = await engine.search_web("distributed systems", limit=3)
    assert cached == []
    assert len(engine.history) == 1


@pytest.mark.asyncio
async def test_search_engine_fallback_chain_and_caching(monkeypatch):
    _clear_search_env(monkeypatch)
    _disable_rate_limiters(monkeypatch)
    monkeypatch.setenv("SEARXNG_URL", "https://searx.local/")
    monkeypatch.setenv("TAVILY_API_KEY", "tv-key")
    monkeypatch.setenv("BRAVE_API_KEY", "br-key")
    monkeypatch.setenv("SERPAPI_API_KEY", "sp-key")

    engine = AgentSearchEngine()
    attempted = []

    async def fail_searxng(query, limit):
        attempted.append(("searxng", query, limit))
        return None

    async def fail_tavily(query, limit, depth):
        attempted.append(("tavily", query, limit, depth))
        raise httpx.ConnectError("upstream down")

    async def empty_brave(query, limit):
        attempted.append(("brave", query, limit))
        return []

    async def ok_serpapi(query, limit):
        attempted.append(("serpapi", query, limit))
        return [
            SearchResult(
                title=None,
                url="https://engineering.acme.org/post/",
                snippet=None,
                provider="serpapi",
            ),
            SearchResult(
                title="Duplicate",
                url="https://engineering.acme.org/post#top",
                snippet="Dup",
                provider="serpapi",
            ),
            SearchResult(
                title="No URL",
                url="",
                snippet="Skip",
                provider="serpapi",
            ),
            SearchResult(
                title="Fragment Only",
                url="#section",
                snippet="Skip",
                provider="serpapi",
            ),
        ]

    monkeypatch.setattr(engine, "_search_searxng", fail_searxng)
    monkeypatch.setattr(engine, "_search_tavily", fail_tavily)
    monkeypatch.setattr(engine, "_search_brave", empty_brave)
    monkeypatch.setattr(engine, "_search_serpapi", ok_serpapi)

    results = await engine.search("acme architecture", limit=4, search_depth="basic")
    assert len(results) == 1
    assert results[0].provider == "serpapi"
    assert results[0].query == "acme architecture"
    assert engine.last_search_blocked is False
    assert engine.history[-1]["provider"] == "serpapi"
    assert len(attempted) == 4

    cached = await engine.search("acme architecture", limit=4, search_depth="basic")
    assert cached == results
    assert len(attempted) == 4


@pytest.mark.asyncio
async def test_search_engine_marks_blocked_when_all_providers_fail(monkeypatch):
    _clear_search_env(monkeypatch)
    _disable_rate_limiters(monkeypatch)
    monkeypatch.setenv("SEARXNG_URL", "https://searx.local")
    monkeypatch.setenv("TAVILY_API_KEY", "tv-key")

    engine = AgentSearchEngine()

    async def none_searxng(query, limit):
        return None

    async def err_tavily(query, limit, depth):
        raise RuntimeError("rate limited")

    monkeypatch.setattr(engine, "_search_searxng", none_searxng)
    monkeypatch.setattr(engine, "_search_tavily", err_tavily)

    results = await engine.search_web("blocked query")
    assert results == []
    assert engine.last_search_blocked is True


@pytest.mark.asyncio
async def test_search_tavily_brave_serpapi_and_searxng_providers(monkeypatch):
    _clear_search_env(monkeypatch)
    monkeypatch.setenv("TAVILY_API_KEY", "tv-secret")
    monkeypatch.setenv("BRAVE_API_KEY", "br-secret")
    monkeypatch.setenv("SERPAPI_API_KEY", "sp-secret")
    monkeypatch.setenv("SEARXNG_URL", "https://searx.internal/")

    async def fake_ssrf(url):
        if "127.0.0.1" in url or not url.startswith("https://"):
            raise SSRFSecurityError("blocked")

    monkeypatch.setattr(search_engine_module, "validate_url_for_ssrf", fake_ssrf)

    calls = []
    responses = [
        _make_response(
            200,
            {
                "results": [
                    {
                        "title": "Tavily Ok",
                        "url": "https://docs.acme.org/a",
                        "content": "Snippet A",
                        "score": "0.88",
                        "published_date": "2026-01-01",
                    },
                    {
                        "title": "Unsafe",
                        "url": "http://127.0.0.1/secret",
                        "content": "Nope",
                    },
                ]
            },
        ),
        _make_response(
            200,
            {
                "web": {
                    "results": [
                        {
                            "title": "Brave Ok",
                            "url": "https://docs.acme.org/b",
                            "description": "Snippet B",
                            "page_age": "2026-02-02",
                        },
                        {
                            "title": "Unsafe",
                            "url": "https://127.0.0.1/private",
                            "description": "Nope",
                        },
                    ]
                }
            },
        ),
        _make_response(
            200,
            {
                "organic_results": [
                    {
                        "title": "Serp Ok",
                        "link": "https://docs.acme.org/c",
                        "snippet": "Snippet C",
                        "date": "2026-03-03",
                    },
                    {
                        "title": "Unsafe",
                        "link": "ftp://docs.acme.org/c",
                        "snippet": "Nope",
                    },
                ]
            },
        ),
        _make_response(
            200,
            {
                "results": [
                    {
                        "title": "Searx Ok",
                        "url": "https://docs.acme.org/d",
                        "content": "Snippet D",
                        "score": 1.5,
                        "publishedDate": "2026-04-04",
                    },
                    {
                        "title": "Unsafe",
                        "url": "https://127.0.0.1/d",
                        "content": "Nope",
                    },
                ]
            },
        ),
        _make_response(429, {}),
        _make_response(200, {"results": [], "unresponsive_engines": [["google", "timeout"]]}),
        _make_response(200, {"results": []}),
    ]

    monkeypatch.setattr(
        search_engine_module.httpx,
        "AsyncClient",
        lambda timeout=None: FakeAsyncClient(responses, calls),
    )

    engine = AgentSearchEngine(timeout=5.0)

    tavily_res = await engine._search_tavily("rust", 5, "advanced")
    assert len(tavily_res) == 1
    assert tavily_res[0].score == 0.88
    assert tavily_res[0].provider == "tavily"

    brave_res = await engine._search_brave("rust", 5)
    assert len(brave_res) == 1
    assert brave_res[0].published_date == "2026-02-02"
    assert brave_res[0].provider == "brave"

    serp_res = await engine._search_serpapi("rust", 5)
    assert len(serp_res) == 1
    assert serp_res[0].url == "https://docs.acme.org/c"
    assert serp_res[0].provider == "serpapi"

    searx_res = await engine._search_searxng("rust", 5)
    assert len(searx_res) == 1
    assert searx_res[0].score == 1.5
    assert searx_res[0].published_date == "2026-04-04"

    assert await engine._search_searxng("rust", 5) is None
    assert await engine._search_searxng("rust", 5) is None
    assert await engine._search_searxng("rust", 5) == []


def test_reject_placeholder_domain_and_normalize_hostname():
    reject_placeholder_domain("")
    reject_placeholder_domain("/relative/path")
    reject_placeholder_domain("https://stripe.com/blog")

    for bad_url in (
        "https://example.com/about",
        "https://sub.example.org/eng",
        "https://example.net.",
        "http://localhost/admin",
        "https://api.service.test/v1",
        "https://company.invalid/jobs",
        "https://docs.example/page",
    ):
        with pytest.raises(PlaceholderDomainError):
            reject_placeholder_domain(bad_url)

    assert _normalize_hostname("8.8.8.8") == "8.8.8.8"
    assert _normalize_hostname("2001:0db8:0000:0000::1") == "2001:db8::1"
    assert _normalize_hostname("Engineering.Stripe.COM.") == "engineering.stripe.com"

    with pytest.raises(SSRFSecurityError, match="Invalid hostname"):
        _normalize_hostname("bad host\x00name")


@pytest.mark.asyncio
async def test_resolve_public_addresses_validation_branches(monkeypatch):
    with pytest.raises(SSRFSecurityError, match="Unsupported URL scheme"):
        await resolve_public_addresses("ftp://public.org/file")

    with pytest.raises(SSRFSecurityError, match="Missing hostname"):
        await resolve_public_addresses("https:///only-path")

    def raise_gaierror(*_args, **_kwargs):
        raise socket.gaierror("Name or service not known")

    monkeypatch.setattr(ssrf_module.socket, "getaddrinfo", raise_gaierror)
    with pytest.raises(SSRFSecurityError, match="Failed to resolve hostname"):
        await resolve_public_addresses("https://unresolvable.org/")

    monkeypatch.setattr(ssrf_module.socket, "getaddrinfo", lambda *_a, **_k: [])
    with pytest.raises(SSRFSecurityError, match="returned no addresses"):
        await resolve_public_addresses("https://empty-dns.org/")

    for blocked_ip in (
        "127.0.0.1",
        "10.0.0.5",
        "172.16.0.1",
        "192.168.1.1",
        "169.254.169.254",
        "0.0.0.0",
        "100.64.0.1",
        "224.0.0.1",
        "::1",
        "fc00::1",
        "fe80::1%eth0",
        "::ffff:127.0.0.1",
        "::ffff:10.1.2.3",
        "64:ff9b::1",
        "64:ff9b:1::1",
    ):
        monkeypatch.setattr(
            ssrf_module.socket,
            "getaddrinfo",
            lambda *_a, ip=blocked_ip, **_k: [
                (socket.AF_INET6 if ":" in ip else socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, 443))
            ],
        )
        with pytest.raises(SSRFSecurityError, match="non-global"):
            await validate_url_for_ssrf("https://target.org/")

    monkeypatch.setattr(
        ssrf_module.socket,
        "getaddrinfo",
        lambda *_a, **_k: [
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("8.8.8.8", 443)),
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("8.8.8.8", 443)),
            (socket.AF_INET6, socket.SOCK_STREAM, 6, "", ("::ffff:1.1.1.1", 443)),
        ],
    )
    resolved = await resolve_public_addresses("https://public.org/")
    assert resolved == ("8.8.8.8", "::ffff:1.1.1.1")
    await validate_url_for_ssrf("https://public.org/")


@pytest.mark.asyncio
async def test_pinned_network_backend_host_check_failover_unix_and_sleep():
    attempts = []
    sleeps = []
    sentinel_stream = object()

    class StubBackend:
        async def connect_tcp(self, host, port, **kwargs):
            attempts.append((host, port, kwargs))
            if host == "8.8.8.8":
                raise ConnectionRefusedError("first ip down")
            return sentinel_stream

        async def sleep(self, seconds):
            sleeps.append(seconds)

    pinned = _PinnedNetworkBackend("Target.Org.", ("8.8.8.8", "1.1.1.1"))
    pinned.backend = StubBackend()

    with pytest.raises(SSRFSecurityError, match="Unexpected connection host"):
        await pinned.connect_tcp("other.org", 443)

    stream = await pinned.connect_tcp("target.org", 443, timeout=2.0)
    assert stream is sentinel_stream
    assert attempts == [("8.8.8.8", 443, {"timeout": 2.0}), ("1.1.1.1", 443, {"timeout": 2.0})]

    failing_pinned = _PinnedNetworkBackend("target.org", ("8.8.8.8",))
    failing_pinned.backend = StubBackend()
    with pytest.raises(ConnectionRefusedError):
        await failing_pinned.connect_tcp("target.org", 443)

    with pytest.raises(SSRFSecurityError, match="Unix socket"):
        await pinned.connect_unix_socket("/var/run/docker.sock")

    await pinned.sleep(0.05)
    assert sleeps == [0.05]


def test_limited_content_decoder_gzip_deflate_raw_deflate_and_errors():
    gzip_dec = _LimitedContentDecoder("gzip")
    gz_bytes = gzip.compress(b"hello gzip world")
    assert gzip_dec.decode(gz_bytes, 64) + gzip_dec.flush(64) == b"hello gzip world"

    deflate_dec = _LimitedContentDecoder("deflate")
    zlib_bytes = zlib.compress(b"hello zlib deflate")
    assert deflate_dec.decode(zlib_bytes, 64) + deflate_dec.flush(64) == b"hello zlib deflate"

    raw_compressor = zlib.compressobj(wbits=-zlib.MAX_WBITS)
    raw_bytes = raw_compressor.compress(b"hello raw deflate") + raw_compressor.flush()
    raw_dec = _LimitedContentDecoder("deflate")
    assert raw_dec.decode(raw_bytes, 64) + raw_dec.flush(64) == b"hello raw deflate"
    assert raw_dec.raw_deflate is True

    with pytest.raises(zlib.error):
        _LimitedContentDecoder("gzip").decode(b"not-valid-gzip", 64)

    bad_deflate = _LimitedContentDecoder("deflate")
    with pytest.raises(zlib.error):
        bad_deflate.decode(b"\xff\xff\xff\xff", 64)


@pytest.mark.asyncio
async def test_pinned_async_client_and_fetch_limited_response_branches(monkeypatch):
    monkeypatch.setattr(
        ssrf_module, "resolve_public_addresses", AsyncMock(return_value=("8.8.8.8",))
    )

    client = await pinned_async_client("https://public.org/page", timeout=3.0)
    assert isinstance(client._transport._pool._network_backend, _PinnedNetworkBackend)
    assert client.follow_redirects is False
    await client.aclose()

    captured_headers = []

    class FakeStreamResponse:
        def __init__(self, status_code, headers, chunks):
            self.status_code = status_code
            self.headers = httpx.Headers(headers)
            self._chunks = chunks
            self.request = httpx.Request("GET", "https://public.org/page")

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        async def aiter_raw(self, chunk_size=None):
            for chunk in self._chunks:
                yield chunk

    class FakePinnedClient:
        def __init__(self, stream_response):
            self._stream_response = stream_response

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        def stream(self, method, url, headers=None):
            captured_headers.append(dict(headers or {}))
            return self._stream_response

    raw_comp = zlib.compressobj(wbits=-zlib.MAX_WBITS)
    raw_deflate_payload = raw_comp.compress(b"deflated content") + raw_comp.flush()

    monkeypatch.setattr(
        ssrf_module,
        "pinned_async_client",
        AsyncMock(
            return_value=FakePinnedClient(
                FakeStreamResponse(
                    200,
                    {"content-encoding": "deflate", "content-length": "999", "x-test": "1"},
                    [raw_deflate_payload],
                )
            )
        ),
    )
    resp = await fetch_limited_response(
        "https://public.org/page", timeout=2.0, headers={}, max_bytes=128
    )
    assert resp.content == b"deflated content"
    assert "content-encoding" not in resp.headers
    assert resp.headers["content-length"] == str(len(b"deflated content"))
    assert captured_headers[-1]["accept-encoding"] == "gzip, deflate"

    monkeypatch.setattr(
        ssrf_module,
        "pinned_async_client",
        AsyncMock(
            return_value=FakePinnedClient(
                FakeStreamResponse(200, {"content-encoding": "br"}, [b"abc"])
            )
        ),
    )
    with pytest.raises(ValueError, match="Unsupported Content-Encoding"):
        await fetch_limited_response(
            "https://public.org/page",
            timeout=2.0,
            headers={"Accept-Encoding": "identity"},
            max_bytes=128,
        )

    monkeypatch.setattr(
        ssrf_module,
        "pinned_async_client",
        AsyncMock(
            return_value=FakePinnedClient(FakeStreamResponse(200, {}, [b"123456"]))
        ),
    )
    with pytest.raises(ResponseTooLargeError, match="Encoded response exceeds"):
        await fetch_limited_response(
            "https://public.org/page",
            timeout=2.0,
            headers={},
            max_bytes=10,
            max_encoded_bytes=4,
        )

    class FlushOverflowDecoder:
        def __init__(self, encoding):
            self.encoding = encoding

        def decode(self, data, output_limit):
            return b"ab"

        def flush(self, output_limit):
            return b"cdef"

    monkeypatch.setattr(ssrf_module, "_LimitedContentDecoder", FlushOverflowDecoder)
    monkeypatch.setattr(
        ssrf_module,
        "pinned_async_client",
        AsyncMock(
            return_value=FakePinnedClient(
                FakeStreamResponse(200, {"content-encoding": "gzip"}, [b"x"])
            )
        ),
    )
    with pytest.raises(ResponseTooLargeError, match="Decoded response exceeds"):
        await fetch_limited_response(
            "https://public.org/page", timeout=2.0, headers={}, max_bytes=4
        )

    class DecodeOverflowDecoder:
        def __init__(self, encoding):
            self.encoding = encoding

        def decode(self, data, output_limit):
            return b"abcdef"

        def flush(self, output_limit):
            return b""

    monkeypatch.setattr(ssrf_module, "_LimitedContentDecoder", DecodeOverflowDecoder)
    monkeypatch.setattr(
        ssrf_module,
        "pinned_async_client",
        AsyncMock(
            return_value=FakePinnedClient(
                FakeStreamResponse(200, {"content-encoding": "gzip"}, [b"x"])
            )
        ),
    )
    with pytest.raises(ResponseTooLargeError, match="Decoded response exceeds"):
        await fetch_limited_response(
            "https://public.org/page", timeout=2.0, headers={}, max_bytes=4
        )


@pytest.mark.asyncio
async def test_safe_research_fetcher_redirects_untitled_and_http_errors(monkeypatch):
    seen_urls = []
    queue = [
        httpx.Response(
            302,
            headers={"Location": "/final"},
            request=httpx.Request("GET", "https://public.org/start"),
        ),
        httpx.Response(
            200,
            content=b"<html><body><script>bad()</script><svg>icon</svg><p>Clean body</p></body></html>",
            request=httpx.Request("GET", "https://public.org/final"),
        ),
    ]

    async def fake_fetch(url, **_kwargs):
        seen_urls.append(url)
        return queue.pop(0)

    monkeypatch.setattr(ssrf_module, "fetch_limited_response", fake_fetch)

    title, text = await SafeResearchFetcher().fetch_clean_text("https://public.org/start")
    assert seen_urls == ["https://public.org/start", "https://public.org/final"]
    assert title == "Untitled"
    assert text == "Clean body"

    async def redirect_without_location(url, **_kwargs):
        return httpx.Response(302, content=b"<title>Still Here</title>ok", request=httpx.Request("GET", url))

    monkeypatch.setattr(ssrf_module, "fetch_limited_response", redirect_without_location)
    title2, text2 = await SafeResearchFetcher().fetch_clean_text("https://public.org/noloc")
    assert title2 == "Still Here"
    assert "ok" in text2

    async def error_response(url, **_kwargs):
        return httpx.Response(500, content=b"boom", request=httpx.Request("GET", url))

    monkeypatch.setattr(ssrf_module, "fetch_limited_response", error_response)
    with pytest.raises(httpx.HTTPStatusError):
        await SafeResearchFetcher().fetch_clean_text("https://public.org/fail")


def test_markdown_reader_html_to_markdown_comprehensive():
    html = """
    <html>
      <head>
        <title>  Engineering Blog  </title>
        <script type="application/ld+json">{"@type": "Article", "name": "Post"}</script>
        <script type="application/ld+json">[{"@type": "BreadcrumbList"}]</script>
        <script type="application/ld+json">{invalid json</script>
      </head>
      <body>
        <header>Top nav</header>
        <div class="cookie-banner">Accept cookies</div>
        <div id="newsletter-modal">Subscribe now</div>
        <article>
          <!-- ignored html comment -->
          <h1>Main Heading</h1>
          <h3>Sub Heading</h3>
          <p>Paragraph text here.</p>
          <pre>line1
line2</pre>
          <code>inline_fn()</code>
          <ul><li>First item</li><li>Second item</li></ul>
          <blockquote>Important quote</blockquote>
          <div>Loose text node</div>
        </article>
        <footer>Footer links</footer>
      </body>
    </html>
    """
    title, md, structured = MarkdownReader.html_to_markdown(html, max_chars=5000)

    assert title == "Engineering Blog"
    assert len(structured) == 2
    assert structured[0]["@type"] == "Article"
    assert structured[1]["@type"] == "BreadcrumbList"
    assert "# Main Heading" in md
    assert "### Sub Heading" in md
    assert "Paragraph text here." in md
    assert "```\nline1\nline2\n```" in md
    assert "`inline_fn()`" in md
    assert "- First item" in md
    assert "> Important quote" in md
    assert "Loose text node" in md
    assert "Accept cookies" not in md
    assert "Subscribe now" not in md
    assert "Top nav" not in md
    assert "Footer links" not in md

    title_fallback, truncated, empty_ld = MarkdownReader.html_to_markdown(
        "<div class='content'><p>0123456789</p></div>", max_chars=5
    )
    assert title_fallback == "Untitled Page"
    assert truncated == "01234"
    assert empty_ld == []


@pytest.mark.asyncio
async def test_safe_reader_fetcher_redirects_statuses_ssrf_and_errors(monkeypatch):
    async def instant_sleep(_seconds):
        return None

    monkeypatch.setattr(reader_module.asyncio, "sleep", instant_sleep)
    monkeypatch.setattr(
        reader_module, "validate_url_for_ssrf", AsyncMock(return_value=None)
    )

    reader = SafeReaderFetcher(timeout_seconds=3.0)
    assert reader._get_domain_lock("a.org") is reader._get_domain_lock("a.org")
    assert reader._get_domain_lock("a.org") is not reader._get_domain_lock("b.org")

    redirect_responses = [
        httpx.Response(
            301,
            headers={"Location": "/moved"},
            request=httpx.Request("GET", "https://docs.org/start"),
        ),
        httpx.Response(
            200,
            content=b"<html><head><title>Moved</title></head><body><main><p>Hello</p></main></body></html>",
            request=httpx.Request("GET", "https://docs.org/moved"),
        ),
    ]

    async def fake_redirect_fetch(url, **_kwargs):
        return redirect_responses.pop(0)

    monkeypatch.setattr(reader_module, "fetch_limited_response", fake_redirect_fetch)
    doc = await reader.fetch_document("https://docs.org/start")
    assert doc.access_status == "success"
    assert doc.status_code == 200
    assert doc.title == "Moved"
    assert "Hello" in doc.markdown
    assert len(doc.content_hash) == 64

    async def no_location_redirect(url, **_kwargs):
        return httpx.Response(302, content=b"<p>No loc</p>", request=httpx.Request("GET", url))

    monkeypatch.setattr(reader_module, "fetch_limited_response", no_location_redirect)
    doc_noloc = await reader.fetch_document("https://docs.org/noloc")
    assert doc_noloc.status_code == 302
    assert doc_noloc.access_status == "success"

    for status, expected_access in (
        (401, "blocked_or_captcha"),
        (403, "blocked_or_captcha"),
        (429, "blocked_or_captcha"),
        (404, "not_found"),
        (502, "error"),
    ):
        async def status_fetch(url, st=status, **_kwargs):
            return httpx.Response(st, content=b"<p>msg</p>", request=httpx.Request("GET", url))

        monkeypatch.setattr(reader_module, "fetch_limited_response", status_fetch)
        res = await reader.fetch_document(f"https://docs.org/s/{status}")
        assert res.status_code == status
        assert res.access_status == expected_access

    async def ssrf_on_hop(_url, **_kwargs):
        raise SSRFSecurityError("redirect to loopback blocked")

    monkeypatch.setattr(reader_module, "fetch_limited_response", ssrf_on_hop)
    blocked_doc = await reader.fetch_document("https://docs.org/ssrf")
    assert blocked_doc.access_status == "ssrf_violation"
    assert blocked_doc.retrieval_method == "unsupported"
    assert blocked_doc.title == "Blocked by Security Policy"

    async def none_fetch(_url, **_kwargs):
        return None

    monkeypatch.setattr(reader_module, "fetch_limited_response", none_fetch)
    err_doc = await reader.fetch_document("https://docs.org/none")
    assert err_doc.access_status == "error"
    assert err_doc.status_code is None

    async def network_err(_url, **_kwargs):
        raise httpx.ReadTimeout("timed out")

    monkeypatch.setattr(reader_module, "fetch_limited_response", network_err)
    timeout_doc = await reader.fetch_document("https://docs.org/timeout")
    assert timeout_doc.access_status == "error"
