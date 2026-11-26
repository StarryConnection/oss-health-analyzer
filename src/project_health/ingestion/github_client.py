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
from urllib.parse import urljoin, urlencode, urlsplit, urlunsplit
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


class _NoPageRedirectHandler(HTTPRedirectHandler):
    """A page stream must not silently change the requested page URL."""

    def redirect_request(self, req: Request, fp: Any, code: int, msg: str,
                         headers: Any, newurl: str) -> Request:
        raise HTTPError(req.full_url, code, "page stream redirect refused", headers, fp)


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
        stop_after_page: Callable[[list[dict[str, Any]]], bool] | None = None,
    ) -> Iterator[dict[str, Any]]:
        """Follow ``rel=next`` links, allowing a stop after a validated page."""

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

            if stop_after_page is not None and stop_after_page(payload):
                return
            url = self._next_url(headers.get("Link"), url)

    def stream_pages(
        self,
        path: str,
        *,
        params: Mapping[str, str | int],
        max_pages: int = 100,
        resume_url: str | None = None,
        pagination_alias: str | None = None,
    ) -> Iterator[dict[str, Any]]:
        """Yield validated complete HTTP pages, including request and next URLs.

        The explicit resume URL must be derived from a separately validated
        checkpoint for this exact request. The limit counts from page one, not
        from the resume point. Redirects are refused for this stream. Identity,
        current access, checkpoint trust and output atomicity are caller duties;
        pages fetched at different times do not form a consistent snapshot.
        """
        # Reuse the checkpoint's exact URL/filter contract without changing the
        # legacy record iterator. Import here avoids its module-level cycle.
        from .github_page_checkpoint import _query, _url_ok

        if type(max_pages) is not int or max_pages <= 0:
            raise ValueError("max_pages must be greater than 0")
        initial = self._build_url(path, params)
        alias_initial = None
        if pagination_alias is not None:
            match = re.fullmatch(
                r'/repos/[^/]+/[^/]+(/issues(?:/events|/comments)?|/commits|/pulls|/contributors|/releases)', path,
            )
            if match is None or not re.fullmatch(r'/repositories/[1-9][0-9]*' + re.escape(match[1]), pagination_alias):
                raise ValueError('invalid pagination alias')
            parts = urlsplit(initial)
            alias_initial = urlunsplit((parts.scheme, parts.netloc, pagination_alias, parts.query, ''))
        def url_ok(candidate):
            return _url_ok(candidate, initial) or (alias_initial is not None and _url_ok(candidate, alias_initial))
        initial_query = _query(initial)
        if (not _url_ok(initial, initial) or initial_query is None
                or int(initial_query.get("page", "1")) != 1):
            raise ValueError("invalid initial page request")
        if "sha" in initial_query and resume_url is not None:
            raise ValueError("fixed-head Commit page resume is not supported")
        url = initial if resume_url is None else resume_url
        if not url_ok(url):
            raise ValueError("invalid resume page URL")
        query = _query(url)
        if (query is None or "before" in query
                or ("after" in query and int(query["page"]) <= 1)):
            raise ValueError("invalid resume page URL")
        page_number = int(query.get("page", "1"))
        if page_number > max_pages:
            raise ValueError("resume page exceeds pagination limit")
        opener = build_opener(_NoPageRedirectHandler())
        expect_empty_end = False
        while url:
            if page_number > max_pages:
                raise GitHubApiError("pagination limit reached before the last page", url=url)
            payload, headers = self._request_json(url, opener=opener)
            if not isinstance(payload, list) or any(not isinstance(item, dict) for item in payload):
                raise GitHubApiError("expected a complete list of JSON objects", url=url)
            get_all = getattr(headers, "get_all", None)
            if callable(get_all):
                link_values = get_all("Link")
                if link_values is not None and (not isinstance(link_values, list)
                                                or any(not isinstance(value, str) for value in link_values)):
                    raise GitHubApiError("invalid pagination Link header", url=url)
                link_header = ",".join(link_values) if link_values is not None else None
            else:
                link_header = headers.get("Link")
            next_url = None
            last_page = None
            seen_relations: set[str] = set()
            if link_header is not None:
                if not isinstance(link_header, str) or not link_header.strip():
                    raise GitHubApiError("invalid pagination Link header", url=url)
                for item in link_header.split(","):
                    # Deliberately accept only unescaped URLs and relation tokens;
                    # unknown or additional parameters fail closed.
                    match = re.fullmatch(
                        r'\s*<([^<>\s,"\\]+)>\s*;\s*rel\s*=\s*(?:"([A-Za-z ]+)"|([A-Za-z]+))\s*',
                        item, flags=re.IGNORECASE,
                    )
                    if not match:
                        raise GitHubApiError("invalid pagination Link header", url=url)
                    relations = (match.group(2) or match.group(3)).lower().split()
                    if not relations or any(relation not in {"first", "prev", "next", "last"} for relation in relations):
                        raise GitHubApiError("unrecognized pagination relation", url=url)
                    link_url = urljoin(url, match.group(1))
                    if not url_ok(link_url):
                        raise GitHubApiError("invalid pagination link", url=url)
                    relation_query = _query(link_url)
                    if relation_query is None:
                        raise GitHubApiError("invalid pagination relation", url=url)
                    if (("after" in relation_query and relations != ["next"])
                            or ("before" in relation_query and relations != ["prev"])):
                        raise GitHubApiError("invalid pagination cursor relation", url=url)
                    for relation in ("first", "prev"):
                        if relation in relations:
                            if relation in seen_relations or relations.count(relation) != 1:
                                raise GitHubApiError("duplicate pagination relation", url=url)
                            seen_relations.add(relation)
                            relation_query = _query(link_url)
                            if relation_query is None:
                                raise GitHubApiError("invalid pagination relation", url=url)
                            relation_page = int(relation_query.get("page", "1"))
                            if (relation == "first" and relation_page != 1) or (
                                relation == "prev" and (page_number <= 1 or relation_page != page_number - 1)
                            ):
                                raise GitHubApiError("inconsistent pagination relation", url=url)
                    if "next" in relations:
                        if next_url is not None or relations.count("next") != 1:
                            raise GitHubApiError("duplicate pagination next link", url=url)
                        next_url = link_url
                    if "last" in relations:
                        if last_page is not None or relations.count("last") != 1:
                            raise GitHubApiError("duplicate pagination last link", url=url)
                        last_query = _query(link_url)
                        if last_query is None:
                            raise GitHubApiError("invalid pagination last link", url=url)
                        last_page = int(last_query.get("page", "1"))
            if last_page is not None and (last_page < page_number or
                    (next_url is None and last_page > page_number)):
                raise GitHubApiError("inconsistent pagination last page", url=url)
            if expect_empty_end and (payload or next_url is not None):
                raise GitHubApiError("expected an empty terminal Commit page", url=url)
            if next_url is not None:
                next_query = _query(next_url)
                if (not url_ok(next_url) or next_query is None
                        or int(next_query.get("page", "1")) != page_number + 1):
                    raise GitHubApiError("invalid pagination next page", url=url)
                if last_page is not None and int(next_query.get("page", "1")) > last_page:
                    # A fixed-head Commit list can expose one empty page after a full final page.
                    if ("sha" not in initial_query or last_page != page_number
                            or len(payload) != int(initial_query.get("per_page", "30"))):
                        raise GitHubApiError("invalid pagination next page", url=url)
                    expect_empty_end = True
            yield {"url": url, "records": payload, "next_url": next_url}
            url = next_url
            page_number += 1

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

    def _request_json(self, url: str, *, opener: Any = None) -> tuple[Any, Mapping[str, str]]:
        request = Request(url, method="GET", headers=self._headers())

        for attempt in range(self.max_retries + 1):
            try:
                with (opener if opener is not None else self._opener).open(request, timeout=self.timeout) as response:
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
