"""Platform-scoped identities and canonical repository/instance inputs."""

from __future__ import annotations

import hashlib
import re
from collections.abc import Mapping
from urllib.parse import urlsplit, urlunsplit


PLATFORMS = ("github", "gitee", "gitlab")
DEFAULT_INSTANCES = {"github": "github-com", "gitee": "gitee-com", "gitlab": "gitlab-com"}
DEFAULT_URLS = {"github": "https://github.com", "gitee": "https://gitee.com", "gitlab": "https://gitlab.com"}
IDENTITY_FIELDS = frozenset({"platform", "instance_url", "remote_id", "path", "visibility", "repository_id"})
REPOSITORY_ID_PATTERN = re.compile(r"^(?:github|gitee|gitlab)-[a-f0-9]{64}$")
INSTANCE_ID_PATTERN = re.compile(r"^[a-z][a-z0-9-]{0,63}$")
_PATH_PART = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_.-]*$")


def normalize_instance_url(value: str) -> str:
    """Accept a plain HTTPS authority and an unambiguous deployment prefix."""
    if not isinstance(value, str) or not value or value != value.strip():
        raise ValueError("instance URL is invalid")
    if any(ord(char) < 33 for char in value) or "\\" in value:
        raise ValueError("instance URL is invalid")
    try:
        parsed = urlsplit(value)
        port = parsed.port
        hostname = parsed.hostname
    except ValueError as exc:
        raise ValueError("instance URL is invalid") from exc
    if (parsed.scheme.casefold() != "https" or not hostname or parsed.username is not None
            or parsed.password is not None or parsed.query or parsed.fragment or "?" in value or "#" in value):
        raise ValueError("instance URL must be a plain HTTPS base URL")
    host = hostname.casefold()
    if "%" in host or host.endswith("."):
        raise ValueError("instance host is invalid")
    authority = f"[{host}]" if ":" in host else host
    if port is not None and port != 443:
        if not 1 <= port <= 65535:
            raise ValueError("instance port is invalid")
        authority += f":{port}"
    path = parsed.path.rstrip("/")
    if "%" in path or "//" in parsed.path or any(part in {".", ".."} for part in path.split("/")):
        raise ValueError("instance path is ambiguous")
    if path and not path.startswith("/"):
        raise ValueError("instance path is invalid")
    return urlunsplit(("https", authority, path, "", ""))


def normalize_platform_repository(value: str, platform: str, instance_url: str) -> str:
    if platform not in PLATFORMS:
        raise ValueError("unsupported platform")
    base = normalize_instance_url(instance_url)
    if platform in {"github", "gitee"} and base != DEFAULT_URLS[platform]:
        raise ValueError("platform instance is not supported")
    if not isinstance(value, str) or not value.strip():
        raise ValueError("repository must not be empty")
    candidate = value.strip()
    if "\\" in candidate or "%" in candidate or any(ord(char) < 32 for char in candidate):
        raise ValueError("repository path is invalid")
    if "://" in candidate:
        try:
            parsed = urlsplit(candidate)
            origin = normalize_instance_url(urlunsplit((parsed.scheme, parsed.netloc, "", "", "")))
        except ValueError as exc:
            raise ValueError("repository URL is invalid") from exc
        base_parts = urlsplit(base)
        expected_origin = urlunsplit((base_parts.scheme, base_parts.netloc, "", "", ""))
        prefix = base_parts.path + "/"
        if (origin != expected_origin or parsed.query or parsed.fragment or "?" in candidate or "#" in candidate
                or not parsed.path.startswith(prefix)):
            raise ValueError("repository URL must belong to the selected instance")
        candidate = parsed.path[len(prefix):].rstrip("/")
    if candidate.endswith(".git"):
        candidate = candidate[:-4]
    parts = candidate.split("/")
    if (len(parts) < 2 or (platform != "gitlab" and len(parts) != 2)
            or any(not _PATH_PART.fullmatch(part) or ".." in part for part in parts)):
        raise ValueError("repository path must identify a project, without a subpage")
    return "/".join(parts)


def repository_identity(platform: str, instance_url: str, remote_id: str | int,
                        path: str, visibility: str = "unknown") -> dict[str, str]:
    base = normalize_instance_url(instance_url)
    normalized_path = normalize_platform_repository(path, platform, base)
    if isinstance(remote_id, bool) or not isinstance(remote_id, (str, int)):
        raise ValueError("remote ID must be decimal")
    raw_id = str(remote_id)
    if not re.fullmatch(r"[0-9]+", raw_id):
        raise ValueError("remote ID must be decimal")
    canonical_id = raw_id.lstrip("0") or "0"
    if visibility not in {"public", "private", "internal", "unknown"}:
        raise ValueError("repository visibility is invalid")
    digest = hashlib.sha256(f"{platform}\n{base}\n{canonical_id}".encode("utf-8")).hexdigest()
    return {"platform": platform, "instance_url": base, "remote_id": canonical_id,
            "path": normalized_path, "visibility": visibility, "repository_id": f"{platform}-{digest}"}


def validate_repository_identity(value: object) -> dict[str, str]:
    if not isinstance(value, Mapping) or set(value) != IDENTITY_FIELDS or not all(isinstance(v, str) for v in value.values()):
        raise ValueError("repository identity fields are invalid")
    expected = repository_identity(value["platform"], value["instance_url"], value["remote_id"], value["path"], value["visibility"])
    if dict(value) != expected:
        raise ValueError("repository identity is not canonical or its hash is inconsistent")
    return expected


def validate_instance_id(value: str) -> str:
    if not isinstance(value, str) or not INSTANCE_ID_PATTERN.fullmatch(value):
        raise ValueError("instance ID must use lowercase letters, digits and hyphens")
    return value


def credential_env_name(platform: str, instance_id: str) -> str:
    if platform not in PLATFORMS:
        raise ValueError("unsupported platform")
    validate_instance_id(instance_id)
    if instance_id == DEFAULT_INSTANCES[platform]:
        return f"{platform.upper()}_TOKEN"
    if platform != "gitlab":
        raise ValueError("custom instances are only supported for GitLab")
    return "GITLAB_TOKEN_" + instance_id.upper().replace("-", "_")
