"""Gitee REST API v5 endpoint mapping used by platform_collector."""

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
    platform = "gitee"

    @staticmethod
    def repository_path(repo: str) -> str:
        owner, name = repo.split("/", maxsplit=1)
        return f"repos/{quote(owner, safe='')}/{quote(name, safe='')}"

    @staticmethod
    def current_path(detail: Mapping[str, Any], requested_path: str) -> str:
        value = detail.get("full_name")
        return value.strip("/") if isinstance(value, str) and value.strip("/") else requested_path

    @staticmethod
    def visibility(detail: Mapping[str, Any]) -> str:
        value = detail.get("visibility")
        if isinstance(value, str) and value.casefold() in {"public", "private", "internal"}:
            return value.casefold()
        private = detail.get("private")
        return "private" if private is True else "public" if private is False else "unknown"

    @staticmethod
    def unavailable_reason(resource: str, detail: Mapping[str, Any]) -> str | None:
        keys = {
            "issues": ("issues_enabled", "has_issues"),
            "pull_requests": ("pull_requests_enabled", "has_pull_requests"),
        }.get(resource, ())
        if any(detail.get(key) is False for key in keys):
            return f"{resource} is disabled for this repository"
        return None

    def resource_requests(
        self,
        resource: str,
        repo: str,
        detail: Mapping[str, Any],
        per_page: int,
    ) -> list[ResourceRequest]:
        owner, name = repo.split("/", maxsplit=1)
        root = f"repos/{quote(owner, safe='')}/{quote(name, safe='')}"
        page_params: dict[str, str | int] = {"per_page": per_page, "page": 1}
        if resource == "commits":
            params = dict(page_params)
            default_branch = detail.get("default_branch")
            if isinstance(default_branch, str) and default_branch:
                params["sha"] = default_branch
            return [ResourceRequest("default_branch", f"{root}/commits", params)]
        if resource == "issues":
            return [
                ResourceRequest(state, f"{root}/issues", {**page_params, "state": state})
                for state in ("open", "progressing", "closed", "rejected")
            ]
        if resource == "pull_requests":
            return [
                ResourceRequest(state, f"{root}/pulls", {**page_params, "state": state})
                for state in ("open", "closed", "merged")
            ]
        endpoints = {
            "contributors": "contributors",
            "releases": "releases",
        }
        endpoint = endpoints.get(resource)
        if endpoint is None:
            raise ValueError(f"unsupported Gitee resource: {resource}")
        return [ResourceRequest("all", f"{root}/{endpoint}", page_params)]
