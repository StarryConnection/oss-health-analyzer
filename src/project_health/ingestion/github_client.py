"""Small synchronous GitHub REST API client used by the local collector."""

from __future__ import annotations

import json
import re
import time
from collections.abc import Callable, Iterator, Mapping
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from http.client import IncompleteRead
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin, urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from project_health import __version__

from .sanitization import sanitize_error_message


class GitHubApiError(RuntimeError):
    """An API, network, response, or pagination error."""

    def __init__(self, message: str, *, status: int | None = None, url: str = "") -> None:
        super().__init__(message)
        self.status = status
        self.url = url


_LINK_PATTERN = re.compile(r"<([^>]+)>\s*;\s*rel=\"([^\"]+)\"")
_RETRYABLE_STATUSES = {429, 500, 502, 503, 504}


def _origin(url: str) -> tuple[str, str, int] | None:
    try:
        parsed = urlsplit(url)
        hostname = parsed.hostname
        port = parsed.port
    except ValueError:
        return None
    if (
        parsed.scheme.lower() not in {"http", "https"}
        or not hostname
        or parsed.username is not None
        or parsed.password is not None
    ):
        return None
    scheme = parsed.scheme.lower()
    default_port = 443 if scheme == "https" else 80
    return scheme, hostname.lower(), port if port is not None else default_port


class _SameOriginRedirectHandler(HTTPRedirectHandler):
    def __init__(self, allowed_origin: tuple[str, str, int]) -> None:
        super().__init__()
        self.allowed_origin = allowed_origin

    def redirect_request(
        self,
        req: Request,
        fp: Any,
        code: int,
        msg: str,
        headers: Any,
        newurl: str,
    ) -> Request:
        if _origin(newurl) != self.allowed_origin:
            raise HTTPError(req.full_url, code, "cross-origin redirect refused", headers, fp)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class GitHubClient:
    """A serial, paginated JSON client for GitHub's REST API."""

    def __init__(
        self,
        *,
        base_url: str = "https://api.github.com",
        token: str | None = None,
        timeout: float = 30.0,
        max_retries: int = 3,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.time,
    ) -> None:
        parsed_base_url = urlsplit(base_url)
        base_origin = _origin(base_url)
        local_http = (
            parsed_base_url.scheme.lower() == "http"
            and parsed_base_url.hostname is not None
            and parsed_base_url.hostname.lower() in {"localhost", "127.0.0.1", "::1"}
        )
        if (
            not base_url.strip()
            or base_url != base_url.strip()
            or base_origin is None
            or (parsed_base_url.scheme.lower() != "https" and not local_http)
            or parsed_base_url.query
            or parsed_base_url.fragment
        ):
            raise ValueError(
                "base_url must use HTTPS (or loopback HTTP) without credentials, query, or fragment"
            )
        if timeout <= 0:
            raise ValueError("timeout must be greater than 0")
        if max_retries < 0:
            raise ValueError("max_retries must not be negative")

        self.base_url = base_url.rstrip("/")
        self._base_origin = base_origin
        self._opener = build_opener(_SameOriginRedirectHandler(base_origin))
        self.token = token or None
        self.timeout = timeout
        self.max_retries = max_retries
        self._sleep = sleep
        self._clock = clock

    def paginate(
        self,
        path: str,
        *,
        params: Mapping[str, str | int],
        max_pages: int = 100,
        on_page: Callable[[int], None] | None = None,
    ) -> Iterator[dict[str, Any]]:
        """Yield records while following GitHub's ``rel=next`` links."""

        if max_pages <= 0:
            raise ValueError("max_pages must be greater than 0")

        url = self._build_url(path, params)
        page_number = 0

        while url:
            if page_number >= max_pages:
                raise GitHubApiError(
                    f"pagination limit reached before the last page ({max_pages})",
                    url=url,
                )

            payload, headers = self._request_json(url)
            page_number += 1
            if on_page is not None:
                on_page(page_number)

            if not isinstance(payload, list):
                raise GitHubApiError(
                    "expected a JSON list from a paginated endpoint",
                    url=url,
                )

            for item in payload:
                if not isinstance(item, dict):
                    raise GitHubApiError(
                        "expected every paginated item to be a JSON object",
                        url=url,
                    )
                yield item

            url = self._next_url(headers.get("Link"), url)

    def get_json(self, path: str) -> dict[str, Any]:
        """GET one JSON object through the same-origin authenticated transport."""

        url = self._build_url(path)
        payload, _headers = self._request_json(url)
        if not isinstance(payload, dict):
            raise GitHubApiError(
                "GitHub returned an invalid repository metadata response",
                url=url,
            )
        return payload

    def _build_url(self, path: str, params: Mapping[str, str | int] | None = None) -> str:
        url = urljoin(f"{self.base_url}/", path.lstrip("/"))
        if _origin(url) != self._base_origin:
            raise ValueError("API resource path must remain on the configured origin")
        if params:
            query = urlencode({key: value for key, value in params.items() if value is not None})
            if query:
                url = f"{url}?{query}"
        return url

    def _request_json(self, url: str) -> tuple[Any, Mapping[str, str]]:
        request = Request(url, method="GET", headers=self._headers())

        for attempt in range(self.max_retries + 1):
            try:
                with self._opener.open(request, timeout=self.timeout) as response:
                    status = getattr(response, "status", None)
                    if status is None:
                        status = response.getcode()
                    status = int(status)
                    headers = response.headers
                    body = response.read()

                if status == 204:
                    return [], headers
                if status < 200 or status >= 300:
                    message = f"GitHub returned HTTP {status}"
                    if not self._should_retry(status, headers, message) or attempt >= self.max_retries:
                        raise GitHubApiError(message, status=status, url=url)
                    self._sleep(self._retry_delay(headers, attempt))
                    continue

                try:
                    return json.loads(body.decode("utf-8")), headers
                except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                    raise GitHubApiError(
                        "GitHub returned an invalid JSON response",
                        status=status,
                        url=url,
                    ) from exc
            except HTTPError as exc:
                headers = exc.headers
                message = sanitize_error_message(
                    self._error_message(exc, url),
                    secrets=(self.token,),
                )
                if not self._should_retry(exc.code, headers, message) or attempt >= self.max_retries:
                    raise GitHubApiError(message, status=exc.code, url=url) from exc
                self._sleep(self._retry_delay(headers, attempt))
            except URLError as exc:
                message = sanitize_error_message(
                    f"GitHub request failed: {exc.reason}",
                    secrets=(self.token,),
                )
                if attempt >= self.max_retries:
                    raise GitHubApiError(message, url=url) from exc
                self._sleep(2**attempt)
            except TimeoutError as exc:
                self._retry_transport_error(
                    url,
                    attempt,
                    "GitHub request timed out",
                    exc,
                )
            except IncompleteRead as exc:
                self._retry_transport_error(
                    url,
                    attempt,
                    "GitHub returned an incomplete response",
                    exc,
                )
            except OSError as exc:
                self._retry_transport_error(
                    url,
                    attempt,
                    "GitHub network I/O failed",
                    exc,
                )
            except GitHubApiError:
                raise

        raise AssertionError("retry loop must return or raise")

    def _retry_transport_error(
        self,
        url: str,
        attempt: int,
        message: str,
        error: Exception,
    ) -> None:
        if attempt >= self.max_retries:
            raise GitHubApiError(message, url=url) from error
        self._sleep(float(min(60, 2**attempt)))

    def _headers(self) -> dict[str, str]:
        headers = {
            "Accept": "application/vnd.github+json",
            "User-Agent": f"project-health/{__version__}",
        }
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        return headers

    def _next_url(self, link_header: str | None, current_url: str) -> str | None:
        if not link_header:
            return None
        for link, relation in _LINK_PATTERN.findall(link_header):
            if relation == "next":
                url = urljoin(current_url, link)
                if _origin(url) != self._base_origin:
                    raise GitHubApiError(
                        "pagination next link must remain on the configured API origin",
                        url=current_url,
                    )
                return url
        return None

    @staticmethod
    def _error_message(error: HTTPError, url: str) -> str:
        try:
            payload = json.loads(error.read().decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError, OSError):
            payload = None

        if isinstance(payload, dict) and isinstance(payload.get("message"), str):
            return f"GitHub returned HTTP {error.code}: {payload['message']}"
        return f"GitHub returned HTTP {error.code} for {url}"

    @staticmethod
    def _should_retry(status: int, headers: Mapping[str, str], message: str) -> bool:
        if status in _RETRYABLE_STATUSES:
            return True
        if status == 403:
            remaining = headers.get("X-RateLimit-Remaining")
            return remaining == "0" or "rate limit" in message.lower()
        return False

    def _retry_delay(self, headers: Mapping[str, str], attempt: int) -> float:
        retry_after = self._seconds_from_retry_after(headers.get("Retry-After"))
        if retry_after is not None:
            return retry_after

        if headers.get("X-RateLimit-Remaining") == "0":
            reset = headers.get("X-RateLimit-Reset")
            if reset:
                try:
                    return max(0.0, float(reset) - self._clock())
                except ValueError:
                    pass

        return float(min(60, 2**attempt))

    @staticmethod
    def _seconds_from_retry_after(value: str | None) -> float | None:
        if not value:
            return None
        try:
            return max(0.0, float(value))
        except ValueError:
            pass

        try:
            retry_at = parsedate_to_datetime(value)
        except (TypeError, ValueError, OverflowError):
            return None
        if retry_at.tzinfo is None:
            retry_at = retry_at.replace(tzinfo=timezone.utc)
        return max(0.0, (retry_at - datetime.now(timezone.utc)).total_seconds())
