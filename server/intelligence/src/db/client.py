import asyncio
import base64
import json
import os
import time
from typing import Any

import httpx
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    surreal_url: str = "http://127.0.0.1:8000"
    surreal_endpoint: str | None = None
    surreal_user: str = "root"
    surreal_pass: str = "root"
    surreal_ns: str = os.environ.get("SURREAL_NS", "mensetsu")
    surreal_db: str = os.environ.get("SURREAL_DB", "production")

    def get_surreal_url(self) -> str:
        """Resolve the effective SurrealDB base URL.

        Returns:
            ``surreal_endpoint`` when configured, otherwise ``surreal_url``.
        """
        return self.surreal_endpoint or self.surreal_url


settings = Settings()


class SurrealQueryError(RuntimeError):
    pass


class SurrealDirectClient:
    def __init__(self, settings: Settings | None = None):
        """Bind the client's endpoint, credentials, and namespace headers.

        A fresh :class:`Settings` is built when none is supplied, re-reading
        the namespace/database environment variables so per-process overrides
        apply even though module-level settings were created at import time.

        Args:
            settings: Optional configuration source.
        """
        st = settings or Settings(
            surreal_ns=os.environ.get("SURREAL_NS", "mensetsu"),
            surreal_db=os.environ.get("SURREAL_DB", "production"),
        )
        self.base_url = st.get_surreal_url().rstrip("/")
        self.auth = (st.surreal_user, st.surreal_pass)
        self.headers = {
            "surreal-ns": st.surreal_ns,
            "surreal-db": st.surreal_db,
            "Accept": "application/json",
        }
        self._client: httpx.AsyncClient | None = None
        self._client_loop: asyncio.AbstractEventLoop | None = None
        self._token: str | None = None
        self._token_expiry: float = 0.0
        self._auth_lock: asyncio.Lock | None = None

    def _get_client(self) -> httpx.AsyncClient:
        """Return the event-loop-bound HTTP client, creating it lazily."""
        loop = asyncio.get_running_loop()
        if self._client is not None and (self._client.is_closed or self._client_loop is not loop):
            stale = self._client
            self._client = None
            self._client_loop = None
            if not stale.is_closed:
                try:
                    loop.create_task(stale.aclose())
                except RuntimeError:
                    pass
        if self._client is None:
            self._client = httpx.AsyncClient(timeout=10.0)
            self._client_loop = loop
        return self._client

    async def aclose(self) -> None:
        """Close the underlying pooled HTTP client if it exists."""
        if self._client is not None and not self._client.is_closed:
            await self._client.aclose()
        self._client = None
        self._client_loop = None
        self._token = None
        self._token_expiry = 0.0
        self._auth_lock = None

    @staticmethod
    def _jwt_expiry(token: str) -> float:
        """Decode a JWT ``exp`` claim without verifying the signature."""
        try:
            payload = token.split(".")[1]
            padded = payload + "=" * (-len(payload) % 4)
            decoded = json.loads(base64.urlsafe_b64decode(padded).decode("utf-8"))
            exp = decoded.get("exp")
            if isinstance(exp, (int, float)):
                return float(exp)
        except Exception:
            pass
        return time.time() + 3000.0

    async def _ensure_auth(self, client: httpx.AsyncClient) -> dict[str, str]:
        """Return request headers with a cached bearer token (or Basic fallback)."""
        loop = asyncio.get_running_loop()
        if self._auth_lock is None or self._client_loop is not loop:
            self._auth_lock = asyncio.Lock()
        async with self._auth_lock:
            if self._token and time.time() < self._token_expiry - 30.0:
                return {**self.headers, "Authorization": f"Bearer {self._token}"}
            user, password = self.auth
            try:
                resp = await client.post(
                    f"{self.base_url}/signin",
                    json={"user": user, "pass": password},
                    headers={"Accept": "application/json"},
                )
                if resp.status_code == 200:
                    token = resp.json().get("token")
                    if isinstance(token, str) and token:
                        self._token = token
                        self._token_expiry = self._jwt_expiry(token)
                        return {**self.headers, "Authorization": f"Bearer {token}"}
            except Exception:
                pass
            return dict(self.headers)

    async def execute_query(self, query: str, vars: dict | None = None) -> list[dict]:
        """Execute a SurrealQL query over HTTP and return per-statement results.

        Bound ``vars`` are emitted as ``LET`` statements before the query so
        no client-side interpolation occurs. Values are sanitized for UTF-16
        surrogates and stripped of ``None`` entries inside dicts/lists (a
        top-level ``None`` is bound as ``NONE``). The pooled HTTP client is reused for the
        lifetime of the event loop with a 10-second request timeout.

        Args:
            query: SurrealQL text, optionally containing ``$param`` references.
            vars: Parameters bound to the query.

        Returns:
            The decoded JSON response: a list with one envelope per statement.

        Raises:
            SurrealQueryError: On an HTTP >= 400 response or when any
                statement in the response has ``status == "ERR"``.
        """
        full_query = query
        if vars:

            def clean_value(val: Any) -> Any:
                """Strip unencodable UTF-16 surrogates from bound values.

                Recurses through dicts/lists. Invalid surrogate data would
                otherwise break JSON encoding of the ``LET`` statements.

                Args:
                    val: A value from the caller's vars mapping.

                Returns:
                    The cleaned value with the same container shape.
                """
                if isinstance(val, str):
                    try:
                        return val.encode("utf-16", "surrogatepass").decode("utf-16")
                    except Exception:
                        return val.encode("utf-8", "ignore").decode("utf-8", "ignore")
                elif isinstance(val, dict):
                    return {k: clean_value(v) for k, v in val.items()}
                elif isinstance(val, list):
                    return [clean_value(v) for v in val]
                return val

            def drop_none(val: Any) -> Any:
                """Remove ``None`` entries from nested dicts/lists before binding.

                SurrealDB treats a missing key and an explicit ``NONE``
                differently inside merges; dropping them keeps updates from
                overwriting existing fields with null.

                Args:
                    val: A value from the caller's vars mapping.

                Returns:
                    The value with ``None`` mapping entries and list items
                    removed recursively.
                """
                if isinstance(val, dict):
                    return {k: drop_none(v) for k, v in val.items() if v is not None}
                if isinstance(val, list):
                    return [drop_none(v) for v in val]
                return val

            let_lines = []
            for k, v in vars.items():
                if v is None:
                    let_lines.append("LET $" + str(k) + " = NONE;")
                    continue
                val_json = json.dumps(drop_none(clean_value(v)), default=str, ensure_ascii=False)
                let_lines.append("LET $" + str(k) + " = " + val_json + ";")
            full_query = "\n".join(let_lines) + "\n" + query
        client = self._get_client()
        headers = await self._ensure_auth(client)
        request_kwargs: dict[str, Any] = {
            "headers": headers,
            "content": full_query.encode("utf-8", "ignore"),
        }
        if "Authorization" not in headers:
            request_kwargs["auth"] = self.auth
        resp = await client.post(f"{self.base_url}/sql", **request_kwargs)
        if resp.status_code == 401:
            self._token = None
            self._token_expiry = 0.0
            headers = await self._ensure_auth(client)
            request_kwargs["headers"] = headers
            if "Authorization" in headers:
                request_kwargs.pop("auth", None)
            else:
                request_kwargs["auth"] = self.auth
            resp = await client.post(f"{self.base_url}/sql", **request_kwargs)
        if resp.status_code >= 400:
            raise SurrealQueryError(f"SurrealDB HTTP {resp.status_code}: {resp.text[:500]}")
        results = resp.json()
        failures = [
            (idx, item.get("result") or item.get("detail"))
            for idx, item in enumerate(results if isinstance(results, list) else [])
            if isinstance(item, dict) and item.get("status") == "ERR"
        ]
        if failures:
            root = next(
                (f for f in failures if "not executed" not in str(f[1]).lower()),
                failures[0],
            )
            raise SurrealQueryError(
                f"SurrealDB statement {root[0]} failed: {root[1]} ({len(failures)} failed statements)"
            )
        return results
