import asyncio
import ipaddress
import socket
import warnings
import zlib
from urllib.parse import urlparse

import httpx
from bs4 import BeautifulSoup, XMLParsedAsHTMLWarning
from httpcore._backends.auto import AutoBackend
from httpcore._backends.base import AsyncNetworkStream

BLOCKED_CIDRS = [
    ipaddress.ip_network("127.0.0.0/8"), ipaddress.ip_network("10.0.0.0/8"),
    ipaddress.ip_network("172.16.0.0/12"), ipaddress.ip_network("192.168.0.0/16"),
    ipaddress.ip_network("169.254.0.0/16"), ipaddress.ip_network("0.0.0.0/8"),
    ipaddress.ip_network("100.64.0.0/10"), ipaddress.ip_network("::1/128"),
    ipaddress.ip_network("fc00::/7"), ipaddress.ip_network("fe80::/10"),
    ipaddress.ip_network("64:ff9b::/96"), ipaddress.ip_network("64:ff9b:1::/48"),
]

class SSRFSecurityError(ValueError):
    pass

class ResponseTooLargeError(ValueError):
    pass

class PlaceholderDomainError(ValueError):
    pass

PLACEHOLDER_DOMAINS = ("example.com", "example.org", "example.net", "localhost")
PLACEHOLDER_TLDS = ("test", "invalid", "example", "localhost")

def reject_placeholder_domain(url: str) -> None:
    """Reject reserved placeholder hosts that never carry real content.

    Guards against fetching example.com-style targets or TLDs reserved for
    documentation/testing.

    Args:
        url: URL whose hostname is checked; empty hostnames are ignored.

    Raises:
        PlaceholderDomainError: If the host is a known placeholder domain or
            uses a reserved placeholder TLD.
    """
    hostname = (urlparse(url).hostname or "").rstrip(".").lower()
    if not hostname:
        return
    is_placeholder = (
        any(hostname == d or hostname.endswith(f".{d}") for d in PLACEHOLDER_DOMAINS)
        or hostname.rsplit(".", 1)[-1] in PLACEHOLDER_TLDS
    )
    if is_placeholder:
        raise PlaceholderDomainError(
            f"'{hostname}' is a reserved placeholder domain with no real company content. "
            "Do not fetch it; search for and read the company's real engineering sources instead."
        )

def _normalize_hostname(hostname: str) -> str:
    """Canonicalize a hostname or IP literal for comparison and DNS lookup.

    IP literals are compressed and lowercased; DNS names are IDNA-encoded to
    ASCII and stripped of a trailing dot.

    Args:
        hostname: Raw host from a URL or socket call.

    Returns:
        The normalized hostname string.

    Raises:
        SSRFSecurityError: If the hostname cannot be parsed or encoded.
    """
    try:
        return ipaddress.ip_address(hostname).compressed.lower().rstrip(".")
    except ValueError:
        try:
            return httpx.URL(f"https://{hostname}").raw_host.decode("ascii").lower().rstrip(".")
        except (httpx.InvalidURL, UnicodeDecodeError) as error:
            raise SSRFSecurityError("Invalid hostname") from error

async def resolve_public_addresses(url: str) -> tuple[str, ...]:
    """Resolve a URL host and verify every answer is a public address.

    Implements the SSRF policy: only http/https are allowed, all DNS answers
    must be global unicast addresses, IPv4-mapped IPv6 addresses are checked
    as IPv4, and any private, loopback, link-local, multicast, or reserved
    range is rejected.

    Args:
        url: Absolute URL whose hostname will be resolved.

    Returns:
        The resolved IP address strings, de-duplicated and in resolver order.

    Raises:
        SSRFSecurityError: For unsupported schemes, missing/unresolvable
            hostnames, empty answers, or any address outside the public
            ranges.
    """
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https"):
        raise SSRFSecurityError(f"Unsupported URL scheme: {parsed.scheme}")
    hostname = parsed.hostname
    if not hostname:
        raise SSRFSecurityError("Missing hostname in URL")
    hostname = _normalize_hostname(hostname)
    try:
        loop = asyncio.get_running_loop()
        answers = await loop.getaddrinfo(
            hostname, parsed.port or (443 if parsed.scheme == "https" else 80), type=socket.SOCK_STREAM
        )
    except socket.gaierror as error:
        raise SSRFSecurityError(f"Failed to resolve hostname '{hostname}': {error}") from error
    addresses = tuple(dict.fromkeys(str(entry[4][0]).split("%", 1)[0] for entry in answers))
    if not addresses:
        raise SSRFSecurityError(f"Hostname '{hostname}' returned no addresses")
    for address in addresses:
        ip = ipaddress.ip_address(address)
        if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
            ip = ip.ipv4_mapped
        if (
            not ip.is_global
            or ip.is_unspecified
            or ip.is_multicast
            or ip.is_reserved
            or any(ip in network for network in BLOCKED_CIDRS)
        ):
            raise SSRFSecurityError(
                f"Access to '{hostname}' ({ip}) is blocked: address is non-global, private, or reserved."
            )
    return addresses

async def validate_url_for_ssrf(url: str) -> None:
    """Validate that a URL resolves only to public addresses.

    Args:
        url: Absolute URL to validate.

    Raises:
        SSRFSecurityError: If the URL violates the SSRF policy; see
            :func:`resolve_public_addresses`.
    """
    await resolve_public_addresses(url)


def build_pinned_async_client(
    hostname: str, addresses: tuple[str, ...], *, timeout: float
) -> httpx.AsyncClient:
    """Build an HTTP client pinned to pre-validated addresses.

    Args:
        hostname: Host the request URL uses; must match connection hosts.
        addresses: Pre-validated IP addresses.
        timeout: Request timeout in seconds.

    Returns:
        A client with redirects and environment proxies disabled.
    """
    transport = httpx.AsyncHTTPTransport(trust_env=False)
    transport._pool._network_backend = _PinnedNetworkBackend(  # type: ignore[assignment]
        hostname, addresses
    )
    return httpx.AsyncClient(
        timeout=timeout,
        follow_redirects=False,
        trust_env=False,
        transport=transport,
    )

class _ResolvingValidatedBackend:
    """Resolve and validate the destination on every new connection.

    Used by clients that are constructed synchronously (such as the chat model
    client) so DNS never blocks the event loop and a rebinding host cannot
    bypass validation. Pooled connections stay pinned to the validated IP they
    connected to.
    """

    def __init__(self, hostname: str, *, allow_private: bool = False):
        self.hostname = _normalize_hostname(hostname)
        self.allow_private = allow_private
        self.backend = AutoBackend()

    async def connect_tcp(self, host: str, port: int, **kwargs) -> AsyncNetworkStream:
        if _normalize_hostname(host) != self.hostname:
            raise SSRFSecurityError(f"Unexpected connection host: {host}")
        try:
            answers = await asyncio.get_running_loop().getaddrinfo(
                self.hostname, port, type=socket.SOCK_STREAM
            )
        except socket.gaierror as error:
            raise SSRFSecurityError(
                f"Failed to resolve hostname '{self.hostname}': {error}"
            ) from error
        addresses = tuple(
            dict.fromkeys(str(entry[4][0]).split("%", 1)[0] for entry in answers)
        )
        if not addresses:
            raise SSRFSecurityError(f"Hostname '{self.hostname}' returned no addresses")
        if not self.allow_private:
            for address in addresses:
                ip = ipaddress.ip_address(address)
                if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
                    ip = ip.ipv4_mapped
                if (
                    not ip.is_global
                    or ip.is_unspecified
                    or ip.is_multicast
                    or ip.is_reserved
                    or any(ip in network for network in BLOCKED_CIDRS)
                ):
                    raise SSRFSecurityError(
                        f"Access to '{self.hostname}' ({ip}) is blocked: address is non-global, private, or reserved."
                    )
        last_error: Exception | None = None
        for address in addresses:
            try:
                return await self.backend.connect_tcp(address, port, **kwargs)
            except Exception as error:
                last_error = error
        if last_error is not None:
            raise last_error
        raise SSRFSecurityError(f"No reachable IP addresses for {self.hostname}")

    async def connect_unix_socket(self, path: str, **kwargs):
        raise SSRFSecurityError("Unix socket connections are not permitted")

    async def sleep(self, seconds: float) -> None:
        await self.backend.sleep(seconds)


def build_resolving_async_client(
    hostname: str,
    *,
    timeout: float,
    allow_private: bool = False,
) -> httpx.AsyncClient:
    """Build an HTTP client that validates DNS asynchronously per connection.

    Args:
        hostname: Host the request URL uses; must match connection hosts.
        timeout: Request timeout in seconds.
        allow_private: Permit private/loopback targets for allowlisted hosts.

    Returns:
        A client with redirects and environment proxies disabled.
    """
    transport = httpx.AsyncHTTPTransport(trust_env=False)
    transport._pool._network_backend = _ResolvingValidatedBackend(  # type: ignore[assignment]
        hostname, allow_private=allow_private
    )
    return httpx.AsyncClient(
        timeout=timeout,
        follow_redirects=False,
        trust_env=False,
        transport=transport,
    )


class _PinnedNetworkBackend:
    def __init__(self, hostname: str, addresses: tuple[str, ...]):
        """Pin outbound TCP connections to a fixed host and address set.

        Args:
            hostname: Expected host; connections to any other host are
                rejected to prevent DNS rebinding.
            addresses: Pre-validated IP addresses to connect to.
        """
        self.hostname = _normalize_hostname(hostname)
        self.addresses = addresses
        self.backend = AutoBackend()

    async def connect_tcp(self, host: str, port: int, **kwargs) -> AsyncNetworkStream:
        """Open a TCP connection to a pre-validated address.

        Args:
            host: Host requested by the HTTP client; must match the pinned
                hostname exactly.
            port: Destination port.
            **kwargs: Forwarded to the underlying network backend.

        Returns:
            The established network stream.

        Raises:
            SSRFSecurityError: If the requested host differs from the pinned
                hostname (possible DNS rebinding).
            Exception: The last connection error if every pinned address
                fails.
        """
        if _normalize_hostname(host) != self.hostname:
            raise SSRFSecurityError(f"Unexpected connection host: {host}")
        last_error: Exception | None = None
        for address in self.addresses:
            try:
                return await self.backend.connect_tcp(address, port, **kwargs)
            except Exception as error:
                last_error = error
        if last_error is not None:
            raise last_error
        raise SSRFSecurityError(f"No reachable IP addresses for {self.hostname}")

    async def connect_unix_socket(self, path: str, **kwargs):
        """Refuse Unix socket connections, which bypass the SSRF policy.

        Args:
            path: Requested socket path (unused).
            **kwargs: Ignored backend options.

        Raises:
            SSRFSecurityError: Always.
        """
        raise SSRFSecurityError("Unix socket connections are not permitted")

    async def sleep(self, seconds: float) -> None:
        """Delegate a sleep to the wrapped backend.

        Args:
            seconds: Duration to sleep, in seconds.
        """
        await self.backend.sleep(seconds)

class _LimitedContentDecoder:
    """Incremental gzip/deflate decoder with bounded output."""

    def __init__(self, encoding: str):
        """Initialize a decoder for the response's content encoding.

        Args:
            encoding: Either ``"gzip"`` or ``"deflate"``.
        """
        self.encoding = encoding
        self.raw_deflate = False
        self.decoder = self._new_decoder()

    def _new_decoder(self):
        """Create a zlib decompressor matching the configured encoding.

        Returns:
            A decompress object with gzip header handling for ``gzip``, or a
            raw zlib decompressor for ``deflate``.
        """
        if self.encoding == "gzip":
            return zlib.decompressobj(16 + zlib.MAX_WBITS)
        return zlib.decompressobj()

    def decode(self, data: bytes, output_limit: int) -> bytes:
        """Decompress a chunk, bounding the output size.

        Falls back to a raw deflate window once if the server sent a raw
        deflate stream without zlib headers.

        Args:
            data: Compressed bytes from the response stream.
            output_limit: Maximum number of bytes to emit for this chunk.

        Returns:
            The decompressed bytes, at most ``output_limit`` long.

        Raises:
            zlib.error: If the data is not valid for the declared encoding.
        """
        try:
            return self.decoder.decompress(data, output_limit)
        except zlib.error:
            if self.encoding != "deflate" or self.raw_deflate:
                raise
            self.raw_deflate = True
            self.decoder = zlib.decompressobj(-zlib.MAX_WBITS)
            return self.decoder.decompress(data, output_limit)

    def flush(self, output_limit: int) -> bytes:
        """Flush remaining buffered output from the decompressor.

        Args:
            output_limit: Maximum number of bytes to emit.

        Returns:
            Any trailing decompressed bytes.
        """
        return self.decoder.flush(output_limit)

async def pinned_async_client(url: str, *, timeout: float) -> httpx.AsyncClient:
    """Build an HTTP client whose DNS answers are pinned to validated IPs.

    Resolves and checks the URL host, then installs a custom network backend
    so the later connection cannot be redirected to a different address by
    DNS rebinding. Redirects and environment proxy settings are disabled.

    Args:
        url: Absolute URL that will be requested with this client.
        timeout: Request timeout in seconds.

    Returns:
        A configured ``httpx.AsyncClient``.

    Raises:
        SSRFSecurityError: If the URL fails SSRF validation.
    """
    parsed = urlparse(url)
    addresses = await resolve_public_addresses(url)
    return build_pinned_async_client(
        _normalize_hostname(parsed.hostname or ""), addresses, timeout=timeout
    )

async def fetch_limited_response(
    url: str,
    *,
    timeout: float,
    headers: dict[str, str],
    max_bytes: int,
    max_encoded_bytes: int | None = None,
) -> httpx.Response:
    """Perform a GET with strict encoded/decoded size limits.

    Uses the pinned SSRF-safe client, streams the body, transparently
    decodes gzip/deflate, and aborts as soon as either the encoded or decoded
    byte budget is exceeded. Redirects are not followed.

    Args:
        url: Absolute URL to fetch.
        timeout: Request timeout in seconds.
        headers: Request headers; Accept-Encoding defaults to gzip, deflate.
        max_bytes: Maximum decoded body size in bytes.
        max_encoded_bytes: Maximum compressed body size; defaults to
            ``max_bytes``.

    Returns:
        A fully buffered, decoded ``httpx.Response`` with content-encoding and
        content-length headers removed.

    Raises:
        SSRFSecurityError: If the URL fails SSRF validation.
        ResponseTooLargeError: If the body exceeds either byte limit.
        ValueError: If the server uses an unsupported content encoding.
        httpx.HTTPError: On transport or protocol failures.
    """
    encoded_limit = max_bytes if max_encoded_bytes is None else max_encoded_bytes
    request_headers = httpx.Headers(headers)
    if "accept-encoding" not in request_headers:
        request_headers["Accept-Encoding"] = "gzip, deflate"
    client = await pinned_async_client(url, timeout=timeout)
    async with client:
        async with client.stream("GET", url, headers=request_headers) as response:
            encoding = response.headers.get("content-encoding", "identity").strip().lower()
            if encoding not in {"identity", "gzip", "deflate"}:
                raise ValueError(f"Unsupported Content-Encoding: {encoding}")
            decoder = None if encoding == "identity" else _LimitedContentDecoder(encoding)
            chunks: list[bytes] = []
            encoded_size = 0
            decoded_size = 0
            async for raw_chunk in response.aiter_raw(
                chunk_size=min(64 * 1024, encoded_limit + 1)
            ):
                encoded_size += len(raw_chunk)
                if encoded_size > encoded_limit:
                    raise ResponseTooLargeError(
                        f"Encoded response exceeds {encoded_limit} byte limit"
                    )
                decoded_chunk = (
                    raw_chunk
                    if decoder is None
                    else decoder.decode(raw_chunk, max_bytes - decoded_size + 1)
                )
                decoded_size += len(decoded_chunk)
                if decoded_size > max_bytes:
                    raise ResponseTooLargeError(
                        f"Decoded response exceeds {max_bytes} byte limit"
                    )
                chunks.append(decoded_chunk)
            if decoder is not None:
                final_chunk = decoder.flush(max_bytes - decoded_size + 1)
                decoded_size += len(final_chunk)
                if decoded_size > max_bytes:
                    raise ResponseTooLargeError(
                        f"Decoded response exceeds {max_bytes} byte limit"
                    )
                chunks.append(final_chunk)
            response_headers = httpx.Headers(response.headers)
            response_headers.pop("content-encoding", None)
            response_headers.pop("content-length", None)
            return httpx.Response(
                response.status_code,
                headers=response_headers,
                content=b"".join(chunks),
                request=response.request,
            )

class SafeResearchFetcher:
    def __init__(self, timeout_seconds: float = 10.0, max_bytes: int = 5 * 1024 * 1024):
        """Store fetch limits used by :meth:`fetch_clean_text`.

        Args:
            timeout_seconds: Per-request timeout in seconds.
            max_bytes: Maximum decoded response body size in bytes.
        """
        self.timeout = timeout_seconds
        self.max_bytes = max_bytes

    async def fetch_clean_text(self, url: str) -> tuple[str, str]:
        """Fetch a page and return its title and visible text.

        Follows up to three redirects manually, raises on non-2xx final
        responses, removes scripts/styles/iframes/svg, and collapses the
        remaining text with newline separators.

        Args:
            url: Absolute URL to fetch.

        Returns:
            A tuple of (page title or ``"Untitled"``, visible text).

        Raises:
            SSRFSecurityError: If any hop fails SSRF validation.
            httpx.HTTPStatusError: If the final response has an error status.
            ResponseTooLargeError: If the body exceeds the configured limit.
        """
        current_url = url
        response: httpx.Response | None = None
        for _ in range(3):
            response = await fetch_limited_response(
                current_url, timeout=self.timeout,
                headers={"User-Agent": "MensetsuResearchBot/1.0 (+https://mensetsu.local)"},
                max_bytes=self.max_bytes,
            )
            if response.is_redirect:
                location = response.headers.get("Location")
                if not location:
                    break
                current_url = str(httpx.URL(current_url).join(location))
                continue
            response.raise_for_status()
            break
        assert response is not None
        
        with warnings.catch_warnings():
            warnings.filterwarnings("ignore", category=XMLParsedAsHTMLWarning)
            soup = BeautifulSoup(response.text, "html.parser")
        for elem in soup(["script", "style", "noscript", "iframe", "svg"]):
            elem.decompose()
        title = soup.title.string.strip() if soup.title and soup.title.string else "Untitled"
        return title, soup.get_text(separator="\n", strip=True)
