"""Read-only collection for non-GitHub repository platforms."""

from __future__ import annotations

from collections.abc import Callable, Iterator, Mapping
from datetime import date, datetime, time, timedelta, timezone
from email.utils import parsedate_to_datetime
import hashlib
import json
import math
import os
from pathlib import Path
import re
import ssl
import stat
import time as time_module
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import (
    parse_qsl,
    quote,
    quote_plus,
    urlencode,
    unquote,
    urljoin,
    urlsplit,
    urlunsplit,
)
from urllib.request import HTTPRedirectHandler, Request, build_opener

from project_health.commit_time import COMMITTED_TIME, COMMITTED_TIME_FIELDS, LEGACY_COMMIT_TIME
from .platform_window import window_parameters
from .release_history import ReleaseHistoryCollector
from .resource_reuse import (
    ResourceReuseContractError,
    build_request_descriptor,
    build_resource_proof,
    build_resource_reuse_contract,
    evaluate_resource_reuse,
)
from .sanitization import sanitize_error_message
from .storage import RunStorage


_LINK_RE = re.compile(r"<([^>]+)>\s*;\s*rel\s*=\s*(?:\"([^\"]+)\"|'([^']+)'|([^;\s]+))", re.I)
_RETRYABLE_STATUSES = {429, 500, 502, 503, 504}
_RESOURCE_FILES = {
    "commits": "commits.jsonl",
    "issues": "issues.jsonl",
    "pull_requests": "pull_requests.jsonl",
    "contributors": "contributors.jsonl",
    "releases": "releases.jsonl",
}
_TIMESTAMP_FIELDS = {
    "repository": None,
    "commits": "commit.author.date|authored_date|commit.committer.date|committed_date",
    "issues": "created_at",
    "pull_requests": "created_at",
    "contributors": None,
    "releases": "published_at|released_at|created_at",
}
_REUSE_MANIFEST_MAX_BYTES = 2 * 1024 * 1024
_REUSE_COPY_CHUNK_BYTES = 64 * 1024
_REUSE_PROVENANCE_VERSION = 1


class PlatformApiError(RuntimeError):
    """A safe, URL-free API, transport, response, or pagination error."""

    def __init__(self, message: str, *, status: int | None = None) -> None:
        super().__init__(message)
        self.status = status


class PlatformCollectionCancelled(RuntimeError):
    """Raised when a caller cancels a platform collection."""


class _ResourceReuseCancelled(RuntimeError):
    """Internal cancellation while reading or copying a selected source file."""


class _ReuseSourceChanged(RuntimeError):
    """The selected source changed or failed its file-safety checks."""

    def __init__(self, reason_code: str) -> None:
        self.reason_code = reason_code
        super().__init__(reason_code)


class _ApiPathRedirectHandler(HTTPRedirectHandler):
    def __init__(
        self,
        validator: Callable[[str], bool],
        url_transform: Callable[[str], str] | None = None,
    ) -> None:
        super().__init__()
        self._validator = validator
        self._url_transform = url_transform

    def redirect_request(
        self,
        req: Request,
        fp: Any,
        code: int,
        msg: str,
        headers: Any,
        newurl: str,
    ) -> Request:
        if not self._validator(newurl):
            raise HTTPError(req.full_url, code, "redirect outside configured API path refused", headers, fp)
        if self._url_transform is not None:
            newurl = self._url_transform(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class PlatformRestClient:
    """Small GET-only JSON client constrained to one API origin and prefix."""

    def __init__(
        self,
        *,
        platform: str,
        instance_url: str,
        token: str,
        cancel_requested: Callable[[], bool] | None = None,
        timeout: float = 30.0,
        max_retries: int = 3,
        sleep: Callable[[float], None] = time_module.sleep,
        wall_clock: Callable[[], datetime] | None = None,
        retry_wait_budget: float | None = None,
    ) -> None:
        if platform not in {"gitee", "gitlab"}:
            raise ValueError("platform must be gitee or gitlab")
        parsed = urlsplit(instance_url)
        if (
            parsed.scheme.lower() not in {"https", "http"}
            or not parsed.hostname
            or parsed.username is not None
            or parsed.password is not None
            or parsed.query
            or parsed.fragment
            or instance_url != instance_url.strip()
        ):
            raise ValueError("instance_url must be a plain HTTPS URL without query or fragment")
        local_http = parsed.scheme.lower() == "http" and parsed.hostname.lower() in {
            "localhost",
            "127.0.0.1",
            "::1",
        }
        if parsed.scheme.lower() != "https" and not local_http:
            raise ValueError("instance_url must use HTTPS")
        if timeout <= 0 or max_retries < 0:
            raise ValueError("timeout must be positive and max_retries must not be negative")
        if retry_wait_budget is not None:
            try:
                valid_budget = (
                    not isinstance(retry_wait_budget, bool)
                    and isinstance(retry_wait_budget, (int, float))
                    and math.isfinite(retry_wait_budget)
                    and retry_wait_budget >= 0
                )
            except (OverflowError, TypeError):
                valid_budget = False
            if not valid_budget:
                raise ValueError("retry_wait_budget must be a finite non-negative number")
        if not isinstance(token, str) or not token.strip():
            raise ValueError(
                "a session token is required for this platform instance; set it in the local session and retry"
            )

        self.platform = platform
        self.instance_url = instance_url.rstrip("/")
        self.token = token.strip()
        self.auth_mode = "query" if platform == "gitee" else "header"
        base_path = urlsplit(self.instance_url).path.rstrip("/")
        self.api_prefix = base_path + ("/api/v5" if platform == "gitee" else "/api/v4")
        parsed_instance = urlsplit(self.instance_url)
        default_port = 443 if parsed_instance.scheme.lower() == "https" else 80
        self._origin = (
            parsed_instance.scheme.lower(),
            parsed_instance.hostname.lower(),
            parsed_instance.port or default_port,
        )
        self.api_url = urlunsplit(
            (parsed_instance.scheme, parsed_instance.netloc, self.api_prefix, "", "")
        )
        self.cancel_requested = cancel_requested
        self.timeout = timeout
        self.max_retries = max_retries
        self._sleep = sleep
        self._wall_clock = wall_clock or (lambda: datetime.now(timezone.utc))
        # This limits the sum of retry sleeps for one HTTP request; timeout is per network attempt.
        self._retry_wait_budget = (
            float(retry_wait_budget) if retry_wait_budget is not None else None
        )
        self._opener = build_opener(
            _ApiPathRedirectHandler(
                self._valid_api_url,
                self._authenticated_url if self.auth_mode == "query" else None,
            )
        )

    def _check_cancelled(self) -> None:
        if self.cancel_requested is not None and self.cancel_requested():
            raise PlatformCollectionCancelled("platform collection cancelled")

    def _valid_api_url(self, url: str) -> bool:
        try:
            parsed = urlsplit(url)
            if parsed.username is not None or parsed.password is not None or parsed.fragment:
                return False
            port = parsed.port
        except ValueError:
            return False
        default_port = 443 if parsed.scheme.lower() == "https" else 80
        origin = (
            parsed.scheme.lower(),
            (parsed.hostname or "").lower(),
            port or default_port,
        )
        if origin != self._origin or not parsed.hostname:
            return False
        decoded = unquote(parsed.path)
        if not (decoded == self.api_prefix or decoded.startswith(self.api_prefix + "/")):
            return False
        suffix = decoded[len(self.api_prefix) :]
        return not any(segment in {".", ".."} for segment in suffix.split("/"))

    def _build_url(self, path: str, params: Mapping[str, str | int] | None = None) -> str:
        if not isinstance(path, str) or not path or path.startswith("//"):
            raise ValueError("API resource path is invalid")
        relative = path.lstrip("/")
        if "?" in relative or "#" in relative or "\\" in relative:
            raise ValueError("API resource path must not contain a query, fragment, or backslash")
        url = f"{self.api_url}/{relative}"
        if not self._valid_api_url(url):
            raise ValueError("API resource path must remain inside the configured API prefix")
        if params:
            url = f"{url}?{urlencode(params)}"
        return url

    def get_json(
        self,
        path: str,
        *,
        params: Mapping[str, str | int] | None = None,
    ) -> Any:
        """Fetch one JSON response without exposing URLs or response bodies in errors."""

        url = self._build_url(path, params)
        payload, _headers = self._request_json(url)
        return payload

    def paginate(
        self,
        path: str,
        *,
        params: Mapping[str, str | int],
        max_pages: int,
        on_request: Callable[[int], None] | None = None,
        on_page: Callable[[int], None] | None = None,
        created_since: datetime | None = None,
    ) -> Iterator[dict[str, Any]]:
        if max_pages <= 0:
            raise ValueError("max_pages must be greater than 0")
        per_page = int(params.get("per_page", 100))
        page_number = int(params.get("page", 1))
        url = self._build_url(path, {**params, "page": page_number})
        snapshot = self.platform == "gitee" and re.fullmatch(
            r"/repos/[^/]+/[^/]+/contributors", urlsplit(url).path[len(self.api_prefix):]
        ) is not None
        if snapshot:
            # This native endpoint returns one whole contributor snapshot and
            # does not implement page/per_page, even when the array exceeds 100.
            url = self._build_url(path, {key: value for key, value in params.items()
                                        if key not in {"page", "per_page"}})
        windowed = created_since is not None or any(
            key in params for key in ("since", "until", "created_after", "created_before")
        )
        if created_since is not None and (
            params.get("sort") != "created" or params.get("direction") != "desc"
        ):
            raise ValueError("creation boundary requires explicit descending creation order")
        base_url = url
        previous_created: datetime | None = None
        visited: set[str] = set()

        while url:
            self._check_cancelled()
            if not self._valid_api_url(url):
                raise PlatformApiError("pagination URL escaped the configured API prefix")
            if url in visited:
                raise PlatformApiError("pagination repeated a page URL")
            if len(visited) >= max_pages:
                raise PlatformApiError(
                    f"pagination limit reached before the last page ({max_pages}); "
                    "increase max_pages and retry to complete this resource"
                )
            visited.add(url)
            if on_request is not None:
                on_request(len(visited))
            payload, headers = self._request_json(url)
            if on_page is not None:
                on_page(len(visited))
            if not isinstance(payload, list):
                raise PlatformApiError("expected a JSON list from a paginated endpoint")
            boundary_reached = False
            for item in payload:
                if not isinstance(item, dict):
                    raise PlatformApiError("expected every paginated item to be a JSON object")
                if created_since is not None:
                    created = _parse_timestamp(item.get("created_at"))
                    if created is None or (previous_created is not None and created > previous_created):
                        raise PlatformApiError("creation-ordered window pagination has missing or out-of-order timestamps")
                    previous_created = created
                    boundary_reached = boundary_reached or created < created_since
                yield item

            normalized_headers = {key.casefold(): value for key, value in headers.items()}
            next_url = self._next_url(normalized_headers.get("link"), url)
            if snapshot:
                if next_url is not None or normalized_headers.get("x-next-page", "").strip():
                    raise PlatformApiError("contributor snapshot unexpectedly advertised pagination")
                total = normalized_headers.get("total_count")
                if total is not None and (not total.isdigit() or int(total) != len(payload)):
                    raise PlatformApiError("contributor snapshot total count is inconsistent")
                return
            if next_url is not None and windowed:
                if urlsplit(next_url).path != urlsplit(base_url).path:
                    raise PlatformApiError("window pagination link changed the resource endpoint")
                pages = [value for key, value in parse_qsl(urlsplit(next_url).query) if key == "page"]
                if len(pages) != 1 or not pages[0].isdigit() or int(pages[0]) != self._current_page(url, page_number) + 1:
                    raise PlatformApiError("window pagination link did not advance to the next consecutive page")
                # Use only the page cursor, never a server Link that drops or
                # changes the frozen branch, state, or window parameters.
                next_url = self._page_url(base_url, int(pages[0]))
            if boundary_reached:
                return
            if next_url is not None:
                url = next_url
                continue
            next_page = normalized_headers.get("x-next-page")
            if windowed and next_page and (not next_page.isdigit() or int(next_page) != self._current_page(url, page_number) + 1):
                raise PlatformApiError("window pagination header did not advance to the next consecutive page")
            if next_page and next_page.isdigit():
                url = self._page_url(url, int(next_page))
            elif len(payload) >= per_page:
                # GitLab omits total-count headers for some large endpoints. A full
                # page without Link is not proof that pagination reached the end.
                url = self._page_url(url, self._current_page(url, page_number) + 1)
            else:
                url = ""

    @staticmethod
    def _current_page(url: str, default: int) -> int:
        for key, value in parse_qsl(urlsplit(url).query, keep_blank_values=True):
            if key == "page" and value.isdigit():
                return int(value)
        return default

    def _page_url(self, url: str, page: int) -> str:
        parsed = urlsplit(url)
        query = [(key, value) for key, value in parse_qsl(parsed.query, keep_blank_values=True) if key != "page"]
        query.append(("page", str(page)))
        return urlunsplit((parsed.scheme, parsed.netloc, parsed.path, urlencode(query), ""))

    def _next_url(self, link_header: str | None, current_url: str) -> str | None:
        if not link_header:
            return None
        for link, double_quoted, single_quoted, bare in _LINK_RE.findall(link_header):
            relations = double_quoted or single_quoted or bare
            if "next" not in relations.casefold().split():
                continue
            candidate = urljoin(current_url, link)
            if not self._valid_api_url(candidate):
                raise PlatformApiError("pagination link left the configured API origin or prefix")
            parsed = urlsplit(candidate)
            if self.platform == "gitee" and re.fullmatch(
                r"/repos/[^/]+/[^/]+/issues", parsed.path[len(self.api_prefix):]
            ):
                # Gitee emits its internal created_at sort in Issue Link headers,
                # but the same API accepts only the public spelling created.
                query = parse_qsl(parsed.query, keep_blank_values=True)
                if ("sort", "created_at") in query:
                    query = [(key, "created" if key == "sort" and value == "created_at" else value)
                             for key, value in query]
                    candidate = urlunsplit(parsed._replace(query=urlencode(query)))
            return candidate
        return None

    def _authenticated_url(self, url: str) -> str:
        if self.auth_mode != "query":
            return url
        parsed = urlsplit(url)
        query = [(key, value) for key, value in parse_qsl(parsed.query, keep_blank_values=True) if key != "access_token"]
        query.append(("access_token", self.token))
        return urlunsplit((parsed.scheme, parsed.netloc, parsed.path, urlencode(query), ""))

    def _request_json(self, url: str) -> tuple[Any, Mapping[str, str]]:
        self._check_cancelled()
        if not self._valid_api_url(url):
            raise PlatformApiError("request URL left the configured API origin or prefix")
        request_url = self._authenticated_url(url)
        headers = {
            "Accept": "application/json",
            "User-Agent": "project-health/0.3.0",
        }
        if self.auth_mode == "header":
            headers["PRIVATE-TOKEN"] = self.token
        request = Request(request_url, method="GET", headers=headers)

        waited_seconds = 0.0
        for attempt in range(self.max_retries + 1):
            self._check_cancelled()
            try:
                with self._opener.open(request, timeout=self.timeout) as response:
                    body = response.read()
                    response_headers = dict(response.headers.items())
                try:
                    return json.loads(body.decode("utf-8")), response_headers
                except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                    raise PlatformApiError("platform returned an invalid JSON response") from exc
            except HTTPError as exc:
                if self._should_retry(exc.code, exc.headers) and attempt < self.max_retries:
                    try:
                        delay = self._retry_delay(exc.headers, attempt)
                    except PlatformApiError as retry_error:
                        if retry_error.status is not None:
                            raise
                        raise PlatformApiError(
                            f"{retry_error} (HTTP {exc.code})", status=exc.code
                        ) from None
                    waited_seconds = self._wait_before_retry(
                        delay, waited_seconds, status=exc.code
                    )
                    continue
                raise PlatformApiError(
                    self._http_error_message(exc.code, exc.headers), status=exc.code
                ) from None
            except (URLError, TimeoutError, OSError) as exc:
                reason = exc.reason if isinstance(exc, URLError) else exc
                if isinstance(reason, ssl.SSLError):
                    raise PlatformApiError(f"{self.platform} TLS certificate verification failed") from None
                if attempt >= self.max_retries:
                    kind = "timed out" if isinstance(exc, TimeoutError) else "network request failed"
                    raise PlatformApiError(f"{self.platform} {kind}") from None
                waited_seconds = self._wait_before_retry(
                    float(min(60, 2**attempt)), waited_seconds
                )
        raise AssertionError("retry loop must return or raise")

    @staticmethod
    def _should_retry(status: int, headers: Mapping[str, str]) -> bool:
        if status in _RETRYABLE_STATUSES:
            return True
        lowered = {key.lower(): value for key, value in headers.items()}
        return status == 403 and (
            lowered.get("ratelimit-remaining") == "0"
            or lowered.get("x-ratelimit-remaining") == "0"
        )

    def _http_error_message(self, status: int, headers: Mapping[str, str]) -> str:
        if status == 401:
            return (
                f"{self.platform} returned HTTP 401; authentication was rejected. "
                "Set or refresh the session token for this instance, then retry."
            )
        if status == 403:
            if self._should_retry(status, headers):
                return (
                    f"{self.platform} returned HTTP 403; access may be denied or rate-limited. "
                    "Verify the token permissions and repository access, then retry after the limit resets."
                )
            return (
                f"{self.platform} returned HTTP 403; verify the token permissions and "
                "repository access, then retry."
            )
        if status == 404:
            return (
                f"{self.platform} returned HTTP 404; the repository or resource may be missing "
                "or hidden from this account. Verify the path, instance URL, and access; "
                "the response cannot distinguish these causes."
            )
        if status == 429:
            return (
                f"{self.platform} returned HTTP 429; the server is rate-limiting requests. "
                "Retry later."
            )
        return f"{self.platform} returned HTTP {status}"

    def _retry_delay(self, headers: Mapping[str, str], attempt: int) -> float:
        lowered = {key.lower(): value for key, value in headers.items()}
        retry_after = lowered.get("retry-after")
        if isinstance(retry_after, str):
            retry_after = retry_after.strip()
            if re.fullmatch(r"[0-9]+", retry_after):
                try:
                    return float(int(retry_after.lstrip("0") or "0"))
                except (OverflowError, ValueError):
                    raise PlatformApiError(
                        "Retry-After delay is outside the supported wait range; "
                        "the request was stopped instead of retrying early; retry later"
                    ) from None
            try:
                retry_at = parsedate_to_datetime(retry_after)
                if retry_at.tzinfo is None:
                    retry_at = retry_at.replace(tzinfo=timezone.utc)
                else:
                    retry_at = retry_at.astimezone(timezone.utc)
                now = self._wall_clock()
                if now.tzinfo is None:
                    now = now.replace(tzinfo=timezone.utc)
                else:
                    now = now.astimezone(timezone.utc)
                return max(0.0, (retry_at - now).total_seconds())
            except (TypeError, ValueError, OverflowError):
                pass
        return float(min(60, 2**attempt))

    def _wait_before_retry(
        self, seconds: float, waited_seconds: float, *, status: int | None = None
    ) -> float:
        self._check_cancelled()
        budget = self._retry_wait_budget
        if budget is not None and seconds > budget - waited_seconds:
            status_hint = f" after HTTP {status}" if status is not None else ""
            raise PlatformApiError(
                "configured per-request retry-wait budget would be exceeded"
                f"{status_hint}; no retry was sent early; retry later",
                status=status,
            )
        self._wait(seconds)
        return waited_seconds + seconds

    def _wait(self, seconds: float) -> None:
        end = time_module.monotonic() + seconds
        while True:
            self._check_cancelled()
            remaining = end - time_module.monotonic()
            if remaining <= 0:
                return
            self._sleep(min(0.25, remaining))


def collect_platform_repository(
    config: Any,
    *,
    platform: str,
    instance_url: str,
    repo: str,
    token: str,
    progress_callback: Callable[[dict[str, Any]], None] | None = None,
    cancel_requested: Callable[[], bool] | None = None,
    reuse_source_run: Path | None = None,
) -> Path:
    """Collect one Gitee or GitLab repository into a stable v2 raw directory."""

    platform = platform.casefold() if isinstance(platform, str) else platform
    if platform not in {"gitee", "gitlab"}:
        raise ValueError("platform must be gitee or gitlab")
    since = _config_date(_config_value(config, "since"), "since")
    until = _config_date(_config_value(config, "until"), "until")
    if since > until:
        raise ValueError("since must not be later than until")
    if until == date.max:
        raise ValueError("until must be earlier than 9999-12-31")
    per_page = _config_integer(_config_value(config, "per_page"), "per_page")
    max_pages = _config_integer(_config_value(config, "max_pages"), "max_pages")
    if not 1 <= per_page <= 100:
        raise ValueError("per_page must be between 1 and 100")
    if max_pages <= 0:
        raise ValueError("max_pages must be greater than 0")
    output_root = Path(_config_value(config, "output_dir", Path("data/raw")))

    from project_health.platforms import (
        normalize_instance_url,
        normalize_platform_repository,
        repository_identity,
        validate_repository_identity,
    )

    normalized_instance = normalize_instance_url(instance_url)
    normalized_repo = normalize_platform_repository(repo, platform, normalized_instance)
    # Static imports also let the existing desktop packager discover adapters.
    if platform == "gitee":
        from .gitee import PlatformAdapter
    else:
        from .gitlab import PlatformAdapter
    adapter = PlatformAdapter()
    client = PlatformRestClient(
        platform=platform,
        instance_url=normalized_instance,
        token=token,
        cancel_requested=cancel_requested,
    )
    _notify(progress_callback, phase="repository", platform=platform, repo=normalized_repo)
    repository_detail = client.get_json(adapter.repository_path(normalized_repo))
    if not isinstance(repository_detail, dict):
        raise PlatformApiError("repository detail endpoint did not return an object")

    remote_id = _remote_id(repository_detail.get("id"))
    current_path = adapter.current_path(repository_detail, normalized_repo)
    identity = repository_identity(
        platform,
        normalized_instance,
        remote_id,
        current_path,
        adapter.visibility(repository_detail),
    )
    identity = validate_repository_identity(identity)
    storage = _create_platform_storage(output_root, identity["repository_id"])
    started_at = _format_timestamp(datetime.now(timezone.utc))
    repository_public = _public_repository_detail(repository_detail)
    default_branch = repository_detail.get("default_branch")
    branch = default_branch.strip() if isinstance(default_branch, str) and default_branch.strip() else None
    request_descriptor: dict[str, Any] | None = None
    descriptor_error: str | None = None
    try:
        request_descriptor = build_request_descriptor(
            platform=platform,
            instance_url=normalized_instance,
            repository_identity=identity,
            since=since,
            until=until,
            branch=branch,
            api_url=client.api_url,
            per_page=per_page,
            max_pages=max_pages,
            format_version=2,
        )
    except ResourceReuseContractError as exc:
        # Reuse proof is optional metadata. An unsupported descriptor must not
        # change the existing collector's ability to perform a valid request.
        descriptor_error = exc.reason_code
    reuse_source: dict[str, Any] | None = None
    resource_proofs: dict[str, dict[str, Any]] = {}
    manifest: dict[str, Any] = {
        "schema_version": 2,
        "commit_time_basis": COMMITTED_TIME,
        "status": "running",
        "repo": identity["path"],
        "since": since.isoformat(),
        "until": until.isoformat(),
        "window": {
            "start": _format_timestamp(datetime.combine(since, time.min, tzinfo=timezone.utc)),
            "end_exclusive": _format_timestamp(
                datetime.combine(until + timedelta(days=1), time.min, tzinfo=timezone.utc)
            ),
        },
        "api_url": client.api_url,
        "started_at": started_at,
        "repository_identity": identity,
        "repository_detail": repository_public,
        "resource_provenance": {
            "schema_version": _REUSE_PROVENANCE_VERSION,
            "resources": {},
        },
        "resources": {
            "repository": {
                "path": None,
                "requests": 1,
                "pages": 1,
                "fetched": 1,
                "written": 0,
                "skipped": 0,
                "status": "complete",
                "end_reached": True,
                "time_field": None,
                "snapshot_at": started_at,
            }
        },
    }
    storage.write_manifest(manifest)

    try:
        if request_descriptor is not None:
            try:
                reuse_source = _load_reuse_source(reuse_source_run, cancel_requested)
            except _ResourceReuseCancelled as exc:
                raise PlatformCollectionCancelled("platform collection cancelled") from exc

        for resource, filename in _RESOURCE_FILES.items():
            _check_cancelled(cancel_requested)
            stats: dict[str, Any] = {
                "path": filename,
                "requests": 0,
                "pages": 0,
                "fetched": 0,
                "written": 0,
                "skipped": 0,
                "status": "running",
                "end_reached": True,
                "time_field": COMMITTED_TIME_FIELDS[platform] if resource == "commits" else _TIMESTAMP_FIELDS[resource],
                "snapshot_at": _format_timestamp(datetime.now(timezone.utc)),
            }
            unavailable = adapter.unavailable_reason(resource, repository_detail)
            if unavailable:
                stats.update(status="unavailable", end_reached=False, reason=unavailable)
                manifest["resources"][resource] = stats
                manifest["resource_provenance"]["resources"][resource] = {
                    "source": "collected",
                    **(
                        {"reason_code": descriptor_error}
                        if reuse_source_run is not None and descriptor_error is not None
                        else {}
                    ),
                }
                storage.write_manifest(manifest)
                continue

            records: list[dict[str, Any]] = []
            state_requests: dict[str, Any] = {}
            incomplete_reasons: list[str] = []
            if resource == "commits":
                branch = repository_detail.get("default_branch")
                has_default_branch = isinstance(branch, str) and bool(branch.strip())
                if not has_default_branch:
                    explicit_empty = repository_detail.get("empty_repo") is True
                    status = "complete" if explicit_empty else "incomplete"
                    reason = (
                        "repository is explicitly empty"
                        if explicit_empty
                        else "repository has no default branch and emptiness is not confirmed"
                    )
                    stats.update(
                        status=status,
                        end_reached=explicit_empty,
                        reason=None if explicit_empty else reason,
                    )
                    stats["state_requests"] = {
                        "default_branch": {
                            "status": status,
                            "requests": 0,
                            "pages": 0,
                            "fetched": 0,
                            "end_reached": explicit_empty,
                            **({} if explicit_empty else {"reason": reason}),
                        }
                    }
                    stats["written"] = storage.write_jsonl(filename, [])
                    manifest["resources"][resource] = stats
                    manifest["resource_provenance"]["resources"][resource] = {
                        "source": "collected",
                        **(
                            {"reason_code": "resource_not_complete"}
                            if reuse_source_run is not None
                            else {}
                        ),
                    }
                    if status == "complete" and request_descriptor is not None:
                        file_evidence = _measure_written_resource(storage.run_dir / filename)
                        resource_proofs[resource] = build_resource_proof(
                            request_descriptor,
                            resource,
                            sha256=file_evidence["sha256"],
                            byte_count=file_evidence["byte_count"],
                            record_count=file_evidence["record_count"],
                            snapshot_at=stats["snapshot_at"],
                        )
                        manifest["resource_reuse"] = build_resource_reuse_contract(
                            request_descriptor, resource_proofs
                        )
                    storage.write_manifest(manifest)
                    continue

            reuse_decision: dict[str, Any] = {
                "eligible": False,
                "reason_code": descriptor_error or "source_contract_missing",
            }
            if request_descriptor is not None:
                try:
                    reuse_decision = _try_reuse_resource(
                        reuse_source,
                        resource=resource,
                        filename=filename,
                        target_request=request_descriptor,
                        target_run_dir=storage.run_dir,
                        current_access="confirmed",
                        cancel_requested=cancel_requested,
                    )
                except _ResourceReuseCancelled as exc:
                    raise PlatformCollectionCancelled("platform collection cancelled") from exc
            if reuse_decision["eligible"]:
                reuse_record = reuse_decision["reuse_record"]
                source_stats = reuse_decision["source_stats"]
                copied_file = reuse_decision["copied_file"]
                stats.update(
                    requests=source_stats["requests"],
                    pages=source_stats["pages"],
                    fetched=source_stats["fetched"],
                    written=source_stats["written"],
                    skipped=source_stats["skipped"],
                    status="complete",
                    end_reached=True,
                    snapshot_at=reuse_record["source_snapshot_at"],
                )
                if "state_requests" in source_stats:
                    stats["state_requests"] = source_stats["state_requests"]
                manifest["resources"][resource] = stats
                manifest["resource_provenance"]["resources"][resource] = {
                    "source": "reused",
                    "source_run_id": reuse_record["source_run_id"],
                    "source_repository_identity": reuse_record["source_repository_identity"],
                    "source_snapshot_at": reuse_record["source_snapshot_at"],
                    "reused_at": reuse_record["reused_at"],
                    "source_sha256": reuse_record["source_sha256"],
                    "parameter_fingerprint": reuse_record["parameter_fingerprint"],
                }
                resource_proofs[resource] = build_resource_proof(
                    request_descriptor,
                    resource,
                    sha256=copied_file["sha256"],
                    byte_count=copied_file["byte_count"],
                    record_count=copied_file["record_count"],
                    snapshot_at=reuse_record["source_snapshot_at"],
                )
                manifest["resource_reuse"] = build_resource_reuse_contract(
                    request_descriptor, resource_proofs
                )
                storage.write_manifest(manifest)
                continue

            provenance: dict[str, Any] = {"source": "collected"}
            if reuse_source_run is not None or descriptor_error is not None:
                provenance["reason_code"] = reuse_decision["reason_code"]
            manifest["resource_provenance"]["resources"][resource] = provenance

            requests = adapter.resource_requests(resource, normalized_repo, repository_detail, per_page)
            for request_spec in requests:
                request_spec.params.update(window_parameters(platform, resource, since, until))
            for request_index, request_spec in enumerate(requests):
                _check_cancelled(cancel_requested)
                remaining_pages = max_pages - stats["requests"]
                if remaining_pages <= 0:
                    reason = (
                        f"resource page limit reached before state {request_spec.label} was requested; "
                        "increase max_pages and retry to complete this resource"
                    )
                    incomplete_reasons.append(reason)
                    stats["end_reached"] = False
                    for pending in requests[request_index:]:
                        pending_reason = (
                            f"state was not requested because the {resource} page limit was exhausted"
                        )
                        state_requests[pending.label] = {
                            "status": "incomplete",
                            "requests": 0,
                            "pages": 0,
                            "fetched": 0,
                            "end_reached": False,
                            "reason": pending_reason,
                        }
                        incomplete_reasons.append(pending_reason)
                    break
                before_requests = stats["requests"]
                before_pages = stats["pages"]

                def on_request(page: int, *, label: str = request_spec.label) -> None:
                    stats["requests"] = before_requests + page
                    stats["pages"] = before_pages + page
                    _notify(
                        progress_callback,
                        phase="collection",
                        platform=platform,
                        repo=identity["path"],
                        resource=resource,
                        state=label,
                        page=stats["requests"],
                    )

                state_error: PlatformApiError | None = None
                state_fetched = 0
                try:
                    for record in client.paginate(
                        request_spec.path,
                        params=request_spec.params,
                        max_pages=remaining_pages,
                        on_request=on_request,
                        **({"created_since": datetime.combine(since, time.min, tzinfo=timezone.utc)}
                           if platform == "gitee" and resource in {"issues", "pull_requests"} else {}),
                    ):
                        records.append(record)
                        state_fetched += 1
                        stats["fetched"] += 1
                except PlatformCollectionCancelled:
                    raise
                except PlatformApiError as exc:
                    state_error = exc
                    incomplete_reasons.append(str(exc))
                requests_used = stats["requests"] - before_requests
                pages_used = stats["pages"] - before_pages
                complete = state_error is None
                state_requests[request_spec.label] = {
                    "pages": pages_used,
                    "requests": requests_used,
                    "fetched": state_fetched,
                    "end_reached": complete,
                    "status": "complete" if complete else "incomplete",
                    **({"reason": str(state_error)} if state_error is not None else {}),
                }
                if not complete:
                    stats["end_reached"] = False

            stats["state_requests"] = state_requests
            filtered, skipped, timestamp_unknown, dedupe_unknown = _filter_window(
                resource, records, since, until, platform=platform, commit_time_basis=COMMITTED_TIME
            )
            stats["skipped"] += skipped
            if timestamp_unknown:
                incomplete_reasons.append("one or more records had no usable analysis timestamp")
            if dedupe_unknown:
                incomplete_reasons.append("one or more records had no stable identity for deduplication")
            if incomplete_reasons:
                stats["status"] = "incomplete"
                stats["reason"] = "; ".join(dict.fromkeys(incomplete_reasons))
            else:
                stats["status"] = "complete"
            if stats["status"] in {"complete", "incomplete"}:
                stats["written"] = storage.write_jsonl(filename, filtered)
            manifest["resources"][resource] = stats
            if stats["status"] == "complete" and request_descriptor is not None:
                file_evidence = _measure_written_resource(storage.run_dir / filename)
                if resource == "releases" and stats["end_reached"]:
                    history = ReleaseHistoryCollector(platform, stats["snapshot_at"])
                    for record in records:
                        history.add(record)
                    block = history.finish(
                        repo=identity["path"], run_id=storage.run_dir.name, identity=identity,
                        pages=stats["pages"], releases_sha256=file_evidence["sha256"],
                    )
                    if block is not None:
                        manifest["release_history"] = block
                resource_proofs[resource] = build_resource_proof(
                    request_descriptor,
                    resource,
                    sha256=file_evidence["sha256"],
                    byte_count=file_evidence["byte_count"],
                    record_count=file_evidence["record_count"],
                    snapshot_at=stats["snapshot_at"],
                )
                manifest["resource_reuse"] = build_resource_reuse_contract(
                    request_descriptor, resource_proofs
                )
            storage.write_manifest(manifest)

        manifest["status"] = (
            "partial_failure"
            if any(item.get("status") == "incomplete" for item in manifest["resources"].values())
            else "success"
        )
        manifest["completed_at"] = _format_timestamp(datetime.now(timezone.utc))
        storage.write_manifest(manifest)
        return storage.run_dir
    except PlatformCollectionCancelled as exc:
        manifest["status"] = "failed"
        manifest["completed_at"] = _format_timestamp(datetime.now(timezone.utc))
        manifest["error"] = {"type": type(exc).__name__, "message": str(exc)}
        storage.write_manifest(manifest)
        raise
    except Exception as exc:
        manifest["status"] = "failed"
        manifest["completed_at"] = _format_timestamp(datetime.now(timezone.utc))
        manifest["error"] = {"type": type(exc).__name__, "message": _safe_error(str(exc), token, output_root)}
        storage.write_manifest(manifest)
        raise


def _filter_window(
    resource: str,
    records: list[dict[str, Any]],
    since: date,
    until: date,
    *,
    platform: str,
    commit_time_basis: str = LEGACY_COMMIT_TIME,
) -> tuple[list[dict[str, Any]], int, bool, bool]:
    if resource == "contributors":
        unique, duplicate_count, missing_id = _deduplicate(resource, records, platform=platform)
        return unique, duplicate_count, False, missing_id
    unique, duplicate_count, missing_id = _deduplicate(resource, records, platform=platform)
    start = datetime.combine(since, time.min, tzinfo=timezone.utc)
    end = datetime.combine(until + timedelta(days=1), time.min, tzinfo=timezone.utc)
    accepted: list[dict[str, Any]] = []
    skipped = duplicate_count
    timestamp_unknown = False
    for record in unique:
        timestamp = _record_datetime(resource, record, commit_time_basis=commit_time_basis)
        if timestamp is None:
            skipped += 1
            timestamp_unknown = True
        elif start <= timestamp < end:
            accepted.append(record)
        else:
            skipped += 1
    return accepted, skipped, timestamp_unknown, missing_id


def _deduplicate(
    resource: str, records: list[dict[str, Any]], *, platform: str
) -> tuple[list[dict[str, Any]], int, bool]:
    seen: set[str] = set()
    unique: list[dict[str, Any]] = []
    duplicates = 0
    missing_id = False
    for record in records:
        key = _record_id(resource, record, platform=platform)
        if key is None:
            # Gitee contributors are one native snapshot, not pages to merge.
            # Keep anonymous rows separately; lack of account identity is not
            # evidence that this complete response omitted snapshot entries.
            if not (platform == "gitee" and resource == "contributors"):
                missing_id = True
            unique.append(record)
        elif key in seen:
            duplicates += 1
        else:
            seen.add(key)
            unique.append(record)
    return unique, duplicates, missing_id


def _record_id(resource: str, record: Mapping[str, Any], *, platform: str) -> str | None:
    for key in (("sha", "id") if resource == "commits" else ("id",)):
        value = record.get(key)
        if isinstance(value, (str, int)) and not isinstance(value, bool) and str(value):
            return str(value)
    if platform == "gitlab" and resource == "releases":
        tag_name = record.get("tag_name")
        if isinstance(tag_name, str) and tag_name.strip():
            return f"tag:{tag_name.strip()}"
    if platform in {"gitee", "gitlab"} and resource == "contributors":
        name, email = record.get("name"), record.get("email")
        if (
            isinstance(name, str)
            and name.strip()
            and isinstance(email, str)
            and email.strip()
        ):
            # Snapshot-only key; it must never identify a monthly activity actor.
            return "snapshot:" + json.dumps(
                (name.strip().casefold(), email.strip().casefold()),
                ensure_ascii=False,
                separators=(",", ":"),
            )
    return None


def _record_datetime(
    resource: str, record: Mapping[str, Any], *, commit_time_basis: str = LEGACY_COMMIT_TIME
) -> datetime | None:
    values: list[Any] = []
    if resource == "commits":
        commit = record.get("commit")
        nested_author_date = None
        nested_committer_date = None
        if isinstance(commit, Mapping):
            author = commit.get("author")
            committer = commit.get("committer")
            if isinstance(author, Mapping):
                nested_author_date = author.get("date")
            if isinstance(committer, Mapping):
                nested_committer_date = committer.get("date")
        values.extend(
            (nested_committer_date, record.get("committed_date"))
            if commit_time_basis == COMMITTED_TIME else
            (nested_author_date, record.get("authored_date"), nested_committer_date, record.get("committed_date"))
        )
    elif resource in {"issues", "pull_requests"}:
        values.append(record.get("created_at"))
    elif resource == "releases":
        values.extend((record.get("published_at"), record.get("released_at"), record.get("created_at")))
    else:
        return None
    for value in values:
        parsed = _parse_timestamp(value)
        if parsed is not None:
            return parsed
    return None


def _parse_timestamp(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    try:
        return parsed.astimezone(timezone.utc)
    except OverflowError:
        return None


def _public_repository_detail(detail: Mapping[str, Any]) -> dict[str, Any]:
    allowed = {
        "id",
        "name",
        "full_name",
        "path",
        "path_with_namespace",
        "default_branch",
        "visibility",
        "private",
        "issues_enabled",
        "merge_requests_enabled",
        "has_issues",
        "has_pull_requests",
        "pull_requests_enabled",
        "releases_access_level",
        "created_at",
        "updated_at",
        "empty_repo",
        "archived",
    }
    return {
        key: value
        for key, value in detail.items()
        if key in allowed and (value is None or isinstance(value, (str, int, float, bool)))
    }


def _remote_id(value: Any) -> str:
    if isinstance(value, bool) or not isinstance(value, (str, int)):
        raise PlatformApiError("repository detail did not contain a stable numeric id")
    text = str(value)
    if not text.isdigit() or int(text) <= 0:
        raise PlatformApiError("repository detail did not contain a stable numeric id")
    return str(int(text))


def _load_reuse_source(
    source_run: Path | None,
    cancel_requested: Callable[[], bool] | None,
) -> dict[str, Any] | None:
    if source_run is None:
        return None
    if not isinstance(source_run, Path):
        return {"reason_code": "source_path_unsafe"}
    try:
        _check_reuse_cancelled(cancel_requested)
        run_dir = _safe_existing_path(source_run, directory=True)
        manifest_path = _safe_existing_child(run_dir, "manifest.json")
        manifest_bytes = _read_small_file(manifest_path, _REUSE_MANIFEST_MAX_BYTES, cancel_requested)
        manifest = json.loads(manifest_bytes.decode("utf-8"), object_pairs_hook=_unique_manifest_object)
        if not isinstance(manifest, dict):
            raise _ReuseSourceChanged("source_manifest_invalid")
        return {"run_dir": run_dir, "run_id": run_dir.name, "manifest": manifest}
    except _ResourceReuseCancelled:
        raise
    except _ReuseSourceChanged as exc:
        return {"reason_code": exc.reason_code}
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError):
        return {"reason_code": "source_manifest_invalid"}


def _unique_manifest_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise _ReuseSourceChanged("source_manifest_invalid")
        result[key] = value
    return result


def _try_reuse_resource(
    source: dict[str, Any] | None,
    *,
    resource: str,
    filename: str,
    target_request: Mapping[str, Any],
    target_run_dir: Path,
    current_access: str,
    cancel_requested: Callable[[], bool] | None,
) -> dict[str, Any]:
    if source is None:
        return {"eligible": False, "reason_code": "source_contract_missing"}
    _check_reuse_cancelled(cancel_requested)
    if source.get("reason_code"):
        return {"eligible": False, "reason_code": source["reason_code"]}
    source_manifest = source.get("manifest")
    run_dir = source.get("run_dir")
    source_run_id = source.get("run_id")
    if not isinstance(source_manifest, Mapping) or not isinstance(run_dir, Path):
        return {"eligible": False, "reason_code": "source_manifest_invalid"}

    source_stats, stats_reason = _source_resource_stats(
        source_manifest,
        resource,
        filename,
        platform=target_request.get("platform"),
    )
    if source_stats is None:
        return {"eligible": False, "reason_code": stats_reason}
    try:
        observed = _inspect_resource_file(run_dir, filename, cancel_requested)
    except _ResourceReuseCancelled:
        raise
    except _ReuseSourceChanged as exc:
        return {"eligible": False, "reason_code": exc.reason_code}

    reused_at = _format_timestamp(datetime.now(timezone.utc))
    decision = evaluate_resource_reuse(
        source_manifest,
        source_run_id=source_run_id,
        resource=resource,
        target_request=target_request,
        observed_file={key: observed[key] for key in ("sha256", "byte_count", "record_count")},
        current_access=current_access,
        reused_at=reused_at,
    )
    if not decision["eligible"]:
        return decision

    try:
        copied = _copy_verified_resource(
            run_dir,
            filename,
            target_run_dir,
            observed,
            cancel_requested,
        )
    except _ResourceReuseCancelled:
        raise
    except _ReuseSourceChanged as exc:
        return {"eligible": False, "reason_code": exc.reason_code}

    return {
        **decision,
        "source_stats": source_stats,
        "copied_file": copied,
    }


def _source_resource_stats(
    manifest: Mapping[str, Any],
    resource: str,
    filename: str,
    *,
    platform: object,
) -> tuple[dict[str, Any] | None, str]:
    resources = manifest.get("resources")
    entry = resources.get(resource) if isinstance(resources, Mapping) else None
    if not isinstance(entry, Mapping):
        return None, "resource_not_complete"
    expected_status = "success" if platform == "github" else "complete"
    if entry.get("path") != filename or entry.get("status") != expected_status:
        return None, "resource_not_complete"

    requests = entry.get("requests")
    pages = requests if platform == "github" else entry.get("pages")
    fetched, written, skipped = (
        entry.get("fetched"),
        entry.get("written"),
        entry.get("skipped"),
    )
    counts = (requests, pages, fetched, written, skipped)
    if any(isinstance(value, bool) or not isinstance(value, int) or value < 0 for value in counts):
        return None, "source_manifest_invalid"
    if (
        requests != pages
        or fetched != written + skipped
        or (platform != "github" and entry.get("end_reached") is not True)
    ):
        return None, "source_manifest_invalid"
    snapshot_at = entry.get("snapshot_at")
    if not isinstance(snapshot_at, str) or not _is_valid_utc_timestamp(snapshot_at):
        return None, "source_manifest_invalid"

    result = {
        "requests": requests,
        "pages": pages,
        "fetched": fetched,
        "written": written,
        "skipped": skipped,
        "snapshot_at": snapshot_at,
    }
    if "undated_skipped" in entry:
        undated = entry["undated_skipped"]
        if (platform != "github" or manifest.get("commit_time_basis") != COMMITTED_TIME or resource == "contributors"
                or type(undated) is not int or not 0 <= undated <= skipped):
            return None, "source_manifest_invalid"
        result["undated_skipped"] = undated
    state_requests = entry.get("state_requests")
    if state_requests is not None:
        if not isinstance(state_requests, Mapping) or not state_requests:
            return None, "source_manifest_invalid"
        state_copy: dict[str, dict[str, Any]] = {}
        state_pages = state_fetched = 0
        for label, state in state_requests.items():
            if not isinstance(label, str) or not label.strip() or not isinstance(state, Mapping):
                return None, "source_manifest_invalid"
            state_requests_count = state.get("requests")
            state_pages_count = state.get("pages")
            state_fetched_count = state.get("fetched")
            if (
                state.get("status") != "complete"
                or state.get("end_reached") is not True
                or any(
                    isinstance(value, bool) or not isinstance(value, int) or value < 0
                    for value in (state_requests_count, state_pages_count, state_fetched_count)
                )
                or state_requests_count != state_pages_count
            ):
                return None, "source_manifest_invalid"
            state_pages += state_pages_count
            state_fetched += state_fetched_count
            state_copy[label] = {
                "status": "complete",
                "requests": state_requests_count,
                "pages": state_pages_count,
                "fetched": state_fetched_count,
                "end_reached": True,
            }
        if state_pages != pages or state_fetched != fetched:
            return None, "source_manifest_invalid"
        result["state_requests"] = state_copy
    return result, "eligible"


def _inspect_resource_file(
    run_dir: Path,
    filename: str,
    cancel_requested: Callable[[], bool] | None,
) -> dict[str, Any]:
    _check_reuse_cancelled(cancel_requested)
    path = _safe_existing_child(run_dir, filename)
    try:
        before = path.lstat()
        _require_plain_file(before)
        digest = hashlib.sha256()
        byte_count = record_count = 0
        last_byte = b""
        with path.open("rb") as handle:
            opened = os.fstat(handle.fileno())
            if not _same_file_stat(before, opened):
                raise _ReuseSourceChanged("source_file_evidence_invalid")
            while chunk := handle.read(_REUSE_COPY_CHUNK_BYTES):
                _check_reuse_cancelled(cancel_requested)
                digest.update(chunk)
                byte_count += len(chunk)
                record_count += chunk.count(b"\n")
                last_byte = chunk[-1:]
            after_open = os.fstat(handle.fileno())
        after_path = _safe_existing_child(run_dir, filename).lstat()
        if (
            not _same_file_stat(before, after_open)
            or not _same_file_stat(before, after_path)
            or (byte_count > 0 and last_byte != b"\n")
        ):
            raise _ReuseSourceChanged("source_file_evidence_invalid")
        return {
            "sha256": digest.hexdigest(),
            "byte_count": byte_count,
            "record_count": record_count,
            "_stat": _stat_signature(before),
        }
    except _ReuseSourceChanged:
        raise
    except OSError as exc:
        raise _ReuseSourceChanged("source_file_evidence_invalid") from exc


def _copy_verified_resource(
    source_run_dir: Path,
    filename: str,
    target_run_dir: Path,
    expected: Mapping[str, Any],
    cancel_requested: Callable[[], bool] | None,
) -> dict[str, Any]:
    _check_reuse_cancelled(cancel_requested)
    source_path = _safe_existing_child(source_run_dir, filename)
    target_path = target_run_dir / filename
    partial_path = target_path.with_suffix(f"{target_path.suffix}.partial")
    if target_path.exists() or partial_path.exists():
        raise OSError("target resource file already exists")

    try:
        before = source_path.lstat()
        _require_plain_file(before)
        if _stat_signature(before) != expected.get("_stat"):
            raise _ReuseSourceChanged("source_file_digest_mismatch")
        digest = hashlib.sha256()
        byte_count = record_count = 0
        last_byte = b""
        with source_path.open("rb") as source, partial_path.open("xb") as target:
            opened = os.fstat(source.fileno())
            if not _same_file_stat(before, opened):
                raise _ReuseSourceChanged("source_file_digest_mismatch")
            while chunk := source.read(_REUSE_COPY_CHUNK_BYTES):
                _check_reuse_cancelled(cancel_requested)
                target.write(chunk)
                digest.update(chunk)
                byte_count += len(chunk)
                record_count += chunk.count(b"\n")
                last_byte = chunk[-1:]
            target.flush()
            os.fsync(target.fileno())
            after_open = os.fstat(source.fileno())
        after_path = _safe_existing_child(source_run_dir, filename).lstat()
        copied = {
            "sha256": digest.hexdigest(),
            "byte_count": byte_count,
            "record_count": record_count,
        }
        if (
            not _same_file_stat(before, after_open)
            or not _same_file_stat(before, after_path)
            or copied != {key: expected[key] for key in copied}
            or (byte_count > 0 and last_byte != b"\n")
        ):
            raise _ReuseSourceChanged("source_file_digest_mismatch")
        _check_reuse_cancelled(cancel_requested)
        partial_path.replace(target_path)
        target_evidence = _measure_written_resource(target_path)
        if target_evidence != copied:
            target_path.unlink(missing_ok=True)
            raise OSError("copied resource verification failed")
        return copied
    except BaseException:
        partial_path.unlink(missing_ok=True)
        raise


def _measure_written_resource(path: Path) -> dict[str, Any]:
    try:
        info = path.lstat()
        _require_plain_file(info)
        digest = hashlib.sha256()
        byte_count = record_count = 0
        last_byte = b""
        with path.open("rb") as handle:
            if not _same_file_stat(info, os.fstat(handle.fileno())):
                raise OSError("written resource changed during verification")
            while chunk := handle.read(_REUSE_COPY_CHUNK_BYTES):
                digest.update(chunk)
                byte_count += len(chunk)
                record_count += chunk.count(b"\n")
                last_byte = chunk[-1:]
            after_open = os.fstat(handle.fileno())
        after_path = _safe_existing_child(path.parent, path.name).lstat()
        if (
            not _same_file_stat(info, after_open)
            or not _same_file_stat(info, after_path)
            or (byte_count > 0 and last_byte != b"\n")
        ):
            raise OSError("written resource changed during verification")
    except OSError:
        raise
    return {
        "sha256": digest.hexdigest(),
        "byte_count": byte_count,
        "record_count": record_count,
    }


def _read_small_file(
    path: Path,
    max_bytes: int,
    cancel_requested: Callable[[], bool] | None,
) -> bytes:
    try:
        info = path.lstat()
        _require_plain_file(info)
        if info.st_size > max_bytes:
            raise _ReuseSourceChanged("source_manifest_invalid")
        with path.open("rb") as handle:
            opened = os.fstat(handle.fileno())
            if not _same_file_stat(info, opened):
                raise _ReuseSourceChanged("source_manifest_invalid")
            _check_reuse_cancelled(cancel_requested)
            data = handle.read(max_bytes + 1)
            after_open = os.fstat(handle.fileno())
        after_path = _safe_existing_child(path.parent, path.name).lstat()
        if (
            len(data) > max_bytes
            or not _same_file_stat(info, after_open)
            or not _same_file_stat(info, after_path)
        ):
            raise _ReuseSourceChanged("source_manifest_invalid")
        return data
    except _ReuseSourceChanged:
        raise
    except OSError as exc:
        raise _ReuseSourceChanged("source_manifest_invalid") from exc


def _safe_existing_child(parent: Path, name: str) -> Path:
    if Path(name).name != name or name in {".", ".."}:
        raise _ReuseSourceChanged("source_path_unsafe")
    try:
        parent_path = _safe_existing_path(parent, directory=True)
        candidate = parent_path / name
        resolved = _safe_existing_path(candidate, directory=False)
        if os.path.normcase(os.fspath(resolved.parent)) != os.path.normcase(
            os.fspath(parent_path)
        ) or os.path.commonpath((os.fspath(parent_path), os.fspath(resolved))) != os.fspath(
            parent_path
        ):
            raise _ReuseSourceChanged("source_path_unsafe")
        return resolved
    except _ReuseSourceChanged:
        raise
    except OSError as exc:
        raise _ReuseSourceChanged("source_path_unsafe") from exc


def _safe_existing_path(path: Path, *, directory: bool) -> Path:
    try:
        absolute = Path(os.path.abspath(os.fspath(path)))
        current = Path(absolute.anchor)
        for component in absolute.parts[1:]:
            current = current / component
            info = current.lstat()
            if _is_reparse_or_link(info):
                raise _ReuseSourceChanged("source_path_unsafe")
        info = absolute.lstat()
        if directory and not stat.S_ISDIR(info.st_mode):
            raise _ReuseSourceChanged("source_path_unsafe")
        if not directory:
            _require_plain_file(info)
        return absolute
    except _ReuseSourceChanged:
        raise
    except OSError as exc:
        raise _ReuseSourceChanged("source_path_unsafe") from exc


def _require_plain_file(info: os.stat_result) -> None:
    if (
        _is_reparse_or_link(info)
        or not stat.S_ISREG(info.st_mode)
        or int(getattr(info, "st_nlink", 1)) != 1
    ):
        raise _ReuseSourceChanged("source_file_evidence_invalid")


def _is_reparse_or_link(info: os.stat_result) -> bool:
    reparse_flag = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
    attributes = getattr(info, "st_file_attributes", 0)
    return stat.S_ISLNK(info.st_mode) or bool(attributes & reparse_flag)


def _stat_signature(info: os.stat_result) -> tuple[int, int, int, int]:
    return (
        int(getattr(info, "st_dev", 0)),
        int(getattr(info, "st_ino", 0)),
        int(info.st_size),
        int(getattr(info, "st_mtime_ns", int(info.st_mtime * 1_000_000_000))),
    )


def _same_file_stat(left: os.stat_result, right: os.stat_result) -> bool:
    return _stat_signature(left) == _stat_signature(right)


def _check_reuse_cancelled(callback: Callable[[], bool] | None) -> None:
    if callback is not None and callback():
        raise _ResourceReuseCancelled("resource reuse cancelled")


def _is_valid_utc_timestamp(value: str) -> bool:
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (AttributeError, TypeError, ValueError):
        return False
    return parsed.tzinfo is not None and parsed.utcoffset() == timedelta(0)


def _create_platform_storage(output_root: Path, repository_id: str) -> RunStorage:
    repository_root = output_root / repository_id
    repository_root.mkdir(parents=True, exist_ok=True)
    for _ in range(3):
        run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        run_dir = repository_root / run_id
        try:
            run_dir.mkdir()
            return RunStorage(run_dir)
        except FileExistsError:
            continue
    raise OSError("unable to allocate a unique platform run directory")


def _config_value(config: Any, name: str, default: Any = None) -> Any:
    if isinstance(config, Mapping):
        if name in config:
            return config[name]
    elif hasattr(config, name):
        return getattr(config, name)
    if default is not None:
        return default
    raise ValueError(f"config is missing {name}")


def _config_date(value: Any, name: str) -> date:
    try:
        parsed = date.fromisoformat(value) if isinstance(value, str) else value
    except ValueError as exc:
        raise ValueError(f"{name} must use YYYY-MM-DD") from exc
    if isinstance(parsed, datetime):
        parsed = parsed.date()
    if not isinstance(parsed, date):
        raise ValueError(f"{name} must use YYYY-MM-DD")
    return parsed


def _config_integer(value: Any, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{name} must be an integer")
    return value


def _check_cancelled(callback: Callable[[], bool] | None) -> None:
    if callback is not None and callback():
        raise PlatformCollectionCancelled("platform collection cancelled")


def _notify(callback: Callable[[dict[str, Any]], None] | None, **event: Any) -> None:
    if callback is not None:
        callback(event)


def _safe_error(message: str, token: str, output_root: Path) -> str:
    secrets = (token, quote(token, safe=""), quote_plus(token, safe=""))
    message = sanitize_error_message(
        message,
        secrets=secrets,
        paths=(str(output_root), str(output_root.resolve()), str(Path.cwd()), str(Path.cwd().resolve())),
    )
    return re.sub(r"(?i)(access_token|private-token)=([^&\s]+)", r"\1=[REDACTED]", message)


def _format_timestamp(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
