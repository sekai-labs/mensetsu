import re
from typing import Any

SECRET_KEY_PATTERN = re.compile(r"sk-[A-Za-z0-9]{20,}")
AUTH_HEADER_PATTERN = re.compile(r"(Bearer\s+)[A-Za-z0-9_\-\.]{10,}", re.IGNORECASE)
EMAIL_PATTERN = re.compile(r"[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+")
PHONE_PATTERN = re.compile(r"\b(?:\+?\d{1,3}[-.\s]?)?\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}\b")
SENSITIVE_KEY_PATTERN = re.compile(
    r"(?:^|_)(?:authorization|api_?key|private_?key|secret|password|credential|token)s?(?:_|$)"
)
TOKEN_COUNT_KEYS = frozenset(
    {
        "cached_tokens",
        "completion_tokens",
        "input_tokens",
        "output_tokens",
        "prompt_tokens",
        "token_count",
        "tokens_in",
        "tokens_out",
        "tokens_used",
        "total_tokens",
    }
)

def sanitize_text(text: str) -> str:
    """Redact secrets, credentials, emails, and phone numbers from a string.

    Applied to log payloads and persisted tool output. API-key, bearer-token,
    email, and North-American-style phone patterns are replaced with fixed
    markers; the input is returned unchanged when it is not a string.

    Args:
        text: Value to redact; non-string values pass through untouched.

    Returns:
        The redacted string (or the original non-string value).
    """
    if not isinstance(text, str):
        return text
    text = SECRET_KEY_PATTERN.sub("[REDACTED_API_KEY]", text)
    text = AUTH_HEADER_PATTERN.sub(r"\1[REDACTED_TOKEN]", text)
    text = EMAIL_PATTERN.sub("[REDACTED_EMAIL]", text)
    text = PHONE_PATTERN.sub("[REDACTED_PHONE]", text)
    return text



def _normalize_key(key: Any) -> str:
    """Normalize a mapping key to snake_case for sensitive-name matching.

    Inserts separators at camelCase boundaries, collapses non-alphanumeric
    runs to underscores, and lowercases, so ``apiKey`` and ``api-key`` both
    match the same sensitive-key regex.

    Args:
        key: Key of any type; it is stringified first.

    Returns:
        Lowercase snake_case form of ``key``.
    """
    separated = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", str(key))
    return re.sub(r"[^A-Za-z0-9]+", "_", separated).strip("_").lower()


def sanitize_data(data: Any) -> Any:
    """Recursively redact secrets and PII in JSON-like structures.

    Dictionary values under keys that look sensitive (authorization, token,
    password, credential, private key, and similar) are replaced wholesale
    with ``[REDACTED]`` unless the key is a token *count* such as
    ``total_tokens``. Strings are passed through :func:`sanitize_text`;
    lists and dicts are rebuilt without mutating the input.

    Args:
        data: Arbitrary decoded JSON value.

    Returns:
        A sanitized copy with the same shape for containers.
    """
    if isinstance(data, dict):
        sanitized = {}
        for key, value in data.items():
            normalized_key = _normalize_key(key)
            if normalized_key not in TOKEN_COUNT_KEYS and SENSITIVE_KEY_PATTERN.search(
                normalized_key
            ):
                sanitized[key] = "[REDACTED]"
            else:
                sanitized[key] = sanitize_data(value)
        return sanitized
    if isinstance(data, list):
        return [sanitize_data(item) for item in data]
    if isinstance(data, str):
        return sanitize_text(data)
    return data
