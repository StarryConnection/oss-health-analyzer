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
from urllib.parse import urljoin, urlencode
from urllib.request import Request, urlopen


class GitHubApiError(RuntimeError):
    """An API, network, response, or pagination error."""

    def __init__(self, message: str, *, status: int | None = None, url: str = "") -> None:
        super().__init__(message)
        self.status = status
        self.url = url


_LINK_PATTERN = re.compile(r"<([^>]+)>\s*;\s*rel=\"([^\"]+)\"")
_RETRYABLE_STATUSES = {429, 500, 502, 503, 504}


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
        if not base_url.strip():
            raise ValueError("base_url must not be empty")
        if timeout <= 0:
            raise ValueError("timeout must be greater than 0")
        if max_retries < 0:
            raise ValueError("max_retries must not be negative")

        self.base_url = base_url.rstrip("/")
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

            url = self._next_url(headers.get("Link"))

    def _build_url(self, path: str, params: Mapping[str, str | int] | None = None) -> str:
        url = urljoin(f"{self.base_url}/", path.lstrip("/"))
        if params:
            query = urlencode({key: value for key, value in params.items() if value is not None})
            if query:
                url = f"{url}?{query}"
        return url

    def _request_json(self, url: str) -> tuple[Any, Mapping[str, str]]:
        request = Request(url, method="GET", headers=self._headers())

        for attempt in range(self.max_retries + 1):
            try:
                with urlopen(request, timeout=self.timeout) as response:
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
                message = self._error_message(exc, url)
                if not self._should_retry(exc.code, headers, message) or attempt >= self.max_retries:
                    raise GitHubApiError(message, status=exc.code, url=url) from exc
                self._sleep(self._retry_delay(headers, attempt))
            except URLError as exc:
                message = f"GitHub request failed: {exc.reason}"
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
            "User-Agent": "project-health/0.1.0",
        }
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        return headers

    @staticmethod
    def _next_url(link_header: str | None) -> str | None:
        if not link_header:
            return None
        for url, relation in _LINK_PATTERN.findall(link_header):
            if relation == "next":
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
