"""Redact secrets and local paths from collector errors."""

from __future__ import annotations

import re
from urllib.parse import quote, quote_plus
from collections.abc import Iterable


_URL_PATTERN = re.compile(r"(?i)\bhttps?://[^\s'\"<>]+")
_TOKEN_PATTERN = re.compile(r"(?i)\b(?:gh[pousr]_|github_pat_)[A-Za-z0-9_]{20,}")
_WINDOWS_PATH_PATTERN = re.compile(r"(?i)\b[A-Z]:[\\/][^\r\n]*")


def sanitize_error_message(
    message: str,
    *,
    secrets: Iterable[str | None] = (),
    paths: Iterable[str] = (),
) -> str:
    """Remove credentials, URLs, and known local paths from an error string."""

    for secret in secrets:
        if secret:
            message = message.replace(secret, "[REDACTED]")
            message = message.replace(quote(secret, safe=""), "[REDACTED]").replace(quote_plus(secret, safe=""), "[REDACTED]")
    message = re.sub(r"(?i)(access_token(?:=|%3d)|private-token\s*[:=]\s*)[^\s&]+", r"\1[REDACTED]", message)
    message = _TOKEN_PATTERN.sub("[REDACTED]", message)
    message = _URL_PATTERN.sub("[URL]", message)
    for path in paths:
        if path:
            message = message.replace(path, "[PATH]")
    return _WINDOWS_PATH_PATTERN.sub("[PATH]", message)
