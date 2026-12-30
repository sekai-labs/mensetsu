"""SSRF-safe URL validation and DNS-pinned HTTP clients for server/tutor."""

from __future__ import annotations

import asyncio
import ipaddress
import os
import socket
from urllib.parse import urlparse

import httpx
from httpcore._backends.auto import AutoBackend
from httpcore._backends.base import AsyncNetworkStream

BLOCKED_CIDRS = [
    ipaddress.ip_network("127.0.0.0/8"),
    ipaddress.ip_network("10.0.0.0/8"),
    ipaddress.ip_network("172.16.0.0/12"),
    ipaddress.ip_network("192.168.0.0/16"),
    ipaddress.ip_network("169.254.0.0/16"),
    ipaddress.ip_network("0.0.0.0/8"),
    ipaddress.ip_network("100.64.0.0/10"),
    ipaddress.ip_network("::1/128"),
    ipaddress.ip_network("fc00::/7"),
    ipaddress.ip_network("fe80::/10"),
    ipaddress.ip_network("64:ff9b::/96"),
    ipaddress.ip_network("64:ff9b:1::/48"),
]


class UnsafeURLError(ValueError):
    """Raised when a URL resolves to a disallowed or non-public address."""


class ResolutionError(UnsafeURLError):
    """Raised when a hostname cannot be resolved (transient network failure)."""


def _allowed_private_hosts() -> set[str]:
    raw = os.environ.get("ALLOWED_PRIVATE_HOSTS", "")
    return {entry.strip().lower() for entry in raw.split(",") if entry.strip()}


def _normalize_hostname(hostname: str) -> str:
    try:
        return ipaddress.ip_address(hostname).compressed.lower().rstrip(".")
    except ValueError:
        return httpx.URL(f"https://{hostname}").raw_host.decode("ascii").lower().rstrip(".")


def url_host_is_loopback(url: str) -> bool:
    """Return True when the URL host is explicitly localhost or a loopback IP."""
    hostname = urlparse(url).hostname
    if not hostname:
        return False
    normalized = hostname.lower().rstrip(".")
    if normalized == "localhost":
        return True
    try:
        return ipaddress.ip_address(normalized).is_loopback
    except ValueError:
        return False


async def resolve_checked_addresses(
    url: str,
    *,
    allow_private: bool = False,
) -> tuple[str, int, tuple[str, ...]]:
    """Resolve a URL host and ensure every address is permitted.

    Args:
        url: Absolute HTTP(S) URL.
        allow_private: Permit private/loopback addresses (used for explicit
            local model servers such as Ollama and allowlisted hosts).

    Returns:
        ``(hostname, port, (address, ...))``.

    Raises:
        UnsafeURLError: For bad schemes, credentials, resolution failures, or
            any disallowed address.
    """
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https"):
        raise UnsafeURLError(f"Unsupported URL scheme: {parsed.scheme}")
    if parsed.username or parsed.password:
        raise UnsafeURLError("URLs with embedded credentials are not permitted")
    if not parsed.hostname:
        raise UnsafeURLError("URL is missing a hostname")
    hostname = _normalize_hostname(parsed.hostname)
    port = parsed.port or (443 if parsed.scheme == "https" else 80)

    is_allowlisted = allow_private or hostname in _allowed_private_hosts()
    if not is_allowlisted and hostname in {"localhost"}:
        raise UnsafeURLError(f"Access to '{hostname}' is blocked")

    try:
        infos = await asyncio.get_running_loop().getaddrinfo(
            hostname, port, type=socket.SOCK_STREAM
        )
    except socket.gaierror as error:
        raise ResolutionError(
            f"Failed to resolve hostname '{hostname}': {error}"
        ) from error

    addresses = tuple(
        dict.fromkeys(str(info[4][0]).split("%", 1)[0] for info in infos)
    )
    if not addresses:
        raise ResolutionError(f"Hostname '{hostname}' returned no addresses")

    if not is_allowlisted:
        for address in addresses:
            ip = ipaddress.ip_address(address)
            if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
                ip = ip.ipv4_mapped
            if (
                not ip.is_global
                or ip.is_private
                or ip.is_loopback
                or ip.is_link_local
                or ip.is_reserved
                or ip.is_multicast
                or ip.is_unspecified
                or any(ip in network for network in BLOCKED_CIDRS)
            ):
                raise UnsafeURLError(
                    f"Access to '{hostname}' ({ip}) is blocked: address is non-public"
                )
    return hostname, port, addresses


class _PinnedNetworkBackend:
    """Network backend that connects only to pre-validated addresses."""

    def __init__(self, hostname: str, addresses: tuple[str, ...]):
        self.hostname = _normalize_hostname(hostname)
        self.addresses = addresses
        self.backend = AutoBackend()

    async def connect_tcp(self, host: str, port: int, **kwargs: object) -> AsyncNetworkStream:
        """Connect only when the requested host matches the pinned hostname."""
        if _normalize_hostname(host) != self.hostname:
            raise UnsafeURLError(f"Unexpected connection host: {host}")
        last_error: Exception | None = None
        for address in self.addresses:
            try:
                return await self.backend.connect_tcp(address, port, **kwargs)
            except Exception as error:
                last_error = error
        if last_error is not None:
            raise last_error
        raise UnsafeURLError(f"No reachable IP addresses for {self.hostname}")

    async def connect_unix_socket(self, path: str, **kwargs: object) -> AsyncNetworkStream:
        """Refuse Unix sockets, which would bypass the URL policy."""
        raise UnsafeURLError("Unix socket connections are not permitted")

    async def sleep(self, seconds: float) -> None:
        """Delegate sleep to the wrapped backend."""
        await self.backend.sleep(seconds)


async def pinned_async_client(
    url: str,
    *,
    timeout: float,
    allow_private: bool = False,
) -> httpx.AsyncClient:
    """Build an HTTP client pinned to the validated addresses of ``url``."""
    hostname, _port, addresses = await resolve_checked_addresses(
        url, allow_private=allow_private
    )
    transport = httpx.AsyncHTTPTransport(trust_env=False)
    transport._pool._network_backend = _PinnedNetworkBackend(hostname, addresses)  # type: ignore[assignment]
    return httpx.AsyncClient(
        timeout=timeout,
        follow_redirects=False,
        trust_env=False,
        transport=transport,
    )
