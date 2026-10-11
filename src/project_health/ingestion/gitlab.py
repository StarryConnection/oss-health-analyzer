"""GitLab REST API v4 endpoint mapping used by platform_collector."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping
from urllib.parse import quote


@dataclass(frozen=True)
class ResourceRequest:
    label: str
    path: str
    params: dict[str, str | int]


class PlatformAdapter:
    platform = "gitlab"

    @staticmethod
    def repository_path(repo: str) -> str:
        # GitLab accepts a URL-encoded full namespace path before resolving its ID.
        return f"projects/{quote(repo, safe='')}"

    @staticmethod
    def current_path(detail: Mapping[str, Any], requested_path: str) -> str:
        value = detail.get("path_with_namespace")
        return value.strip("/") if isinstance(value, str) and value.strip("/") else requested_path

    @staticmethod
    def visibility(detail: Mapping[str, Any]) -> str:
        value = detail.get("visibility")
        if isinstance(value, str) and value.casefold() in {"public", "private", "internal"}:
            return value.casefold()
        return "unknown"

    @staticmethod
    def unavailable_reason(resource: str, detail: Mapping[str, Any]) -> str | None:
        keys = {
            "issues": ("issues_enabled",),
            "pull_requests": ("merge_requests_enabled",),
        }.get(resource, ())
        if any(detail.get(key) is False for key in keys):
            label = "merge requests" if resource == "pull_requests" else "issues"
            return f"{label} are disabled for this project"
        if resource == "releases" and detail.get("releases_access_level") == "disabled":
            return "releases are disabled for this project"
        return None

    def resource_requests(
        self,
        resource: str,
        repo: str,
        detail: Mapping[str, Any],
        per_page: int,
    ) -> list[ResourceRequest]:
        project_id = str(detail["id"])
        root = f"projects/{quote(project_id, safe='')}"
        page_params: dict[str, str | int] = {"per_page": per_page, "page": 1}
        if resource == "commits":
            params = dict(page_params)
            default_branch = detail.get("default_branch")
            if isinstance(default_branch, str) and default_branch:
                params["ref_name"] = default_branch
            return [ResourceRequest("default_branch", f"{root}/repository/commits", params)]
        if resource == "issues":
            return [
                ResourceRequest(
                    "all",
                    f"{root}/issues",
                    {**page_params, "scope": "all", "state": "all"},
                )
            ]
        if resource == "pull_requests":
            return [
                ResourceRequest(
                    "all",
                    f"{root}/merge_requests",
                    {**page_params, "scope": "all", "state": "all"},
                )
            ]
        endpoints = {
            "contributors": "repository/contributors",
            "releases": "releases",
        }
        endpoint = endpoints.get(resource)
        if endpoint is None:
            raise ValueError(f"unsupported GitLab resource: {resource}")
        return [ResourceRequest("all", f"{root}/{endpoint}", page_params)]
