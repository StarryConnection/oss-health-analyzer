"""Non-secret instance settings and memory-only, URL-bound credentials."""

from __future__ import annotations

import json
import os
from pathlib import Path
import threading
from typing import Any
from uuid import uuid4

from project_health.platforms import DEFAULT_INSTANCES, DEFAULT_URLS, PLATFORMS, credential_env_name, normalize_instance_url, validate_instance_id


class PlatformRegistry:
    def __init__(self, workspace_root: Path | None = None) -> None:
        self.path = Path(workspace_root) / "data/runtime/platform-instances.json" if workspace_root is not None else None
        self._tokens: dict[tuple[str, str, str], str] = {}
        self._lock = threading.RLock()
        # Persist only the credential's original destination, never its value.
        # A changed/deleted/recreated instance must not inherit an old env PAT.
        _, bindings = self._settings()
        self._environment_bindings = bindings

    def _settings(self) -> tuple[list[dict[str, Any]], dict[str, str]]:
        if self.path is None:
            return [], {}
        self._safe_path()
        if not self.path.exists():
            return [], {}
        try:
            if self.path.stat().st_size > 1024 * 1024:
                raise ValueError
            def unique_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
                result: dict[str, Any] = {}
                for key, value in pairs:
                    if key in result:
                        raise ValueError
                    result[key] = value
                return result
            data = json.loads(self.path.read_text(encoding="utf-8"), object_pairs_hook=unique_pairs)
            if (not isinstance(data, dict) or set(data) not in (
                    {"schema_version", "instances"}, {"schema_version", "instances", "environment_bindings"})
                    or type(data["schema_version"]) is not int or data["schema_version"] != 1
                    or not isinstance(data["instances"], list)):
                raise ValueError
            items = data["instances"]
            ids, urls = set(DEFAULT_INSTANCES.values()), {DEFAULT_URLS["gitlab"]}
            for item in items:
                if (not isinstance(item, dict) or set(item) != {"platform", "instance_id", "name", "base_url", "built_in"}
                        or item["platform"] != "gitlab" or item["built_in"] is not False):
                    raise ValueError
                self._validate_custom(item["instance_id"], item["name"], item["base_url"])
                if item["instance_id"] in ids or item["base_url"] in urls:
                    raise ValueError
                ids.add(item["instance_id"])
                urls.add(item["base_url"])
            bindings = data.get("environment_bindings", {i["instance_id"]: i["base_url"] for i in items})
            if not isinstance(bindings, dict):
                raise ValueError
            for instance_id, url in bindings.items():
                validate_instance_id(instance_id)
                if instance_id in DEFAULT_INSTANCES.values() or normalize_instance_url(url) != url:
                    raise ValueError
            if any(i["instance_id"] not in bindings for i in items):
                raise ValueError
            return items, bindings
        except (OSError, UnicodeError, ValueError, TypeError, KeyError) as exc:
            raise ValueError("platform instance configuration is invalid") from exc

    def instances(self) -> list[dict[str, Any]]:
        result = [{"platform": p, "instance_id": DEFAULT_INSTANCES[p], "name": {"github": "GitHub", "gitee": "Gitee", "gitlab": "GitLab.com"}[p],
                   "base_url": DEFAULT_URLS[p], "built_in": True} for p in PLATFORMS]
        items, _ = self._settings()
        result.extend(items)
        return result

    def get(self, platform: str, instance_id: str | None = None) -> dict[str, Any]:
        if platform not in PLATFORMS:
            raise ValueError("unsupported platform")
        instance_id = instance_id or DEFAULT_INSTANCES[platform]
        for item in self.instances():
            if item["platform"] == platform and item["instance_id"] == instance_id:
                return item
        raise ValueError("selected platform instance is not registered")

    def check_plan(self, plan: Any) -> dict[str, Any]:
        item = self.get(plan.platform, plan.instance_id)
        if item["base_url"] != plan.instance_url:
            raise ValueError("task instance address has changed; retry is blocked")
        return item

    def token(self, platform: str, instance_id: str | None = None) -> str | None:
        item = self.get(platform, instance_id)
        key = (platform, item["instance_id"], item["base_url"])
        with self._lock:
            value = self._tokens.get(key)
        if value is not None:
            return value
        _, bindings = self._settings()
        bound_url = (DEFAULT_URLS[platform] if item["built_in"] else
                     bindings.get(item["instance_id"], self._environment_bindings.get(item["instance_id"])))
        if bound_url != item["base_url"]:
            return None
        return os.getenv(credential_env_name(platform, item["instance_id"]), "").strip() or None

    def set_token(self, platform: str, instance_id: str, token: str) -> dict[str, Any]:
        item = self.get(platform, instance_id)
        if not isinstance(token, str) or len(token) > 4096 or any(ord(c) < 32 for c in token):
            raise ValueError("credential is invalid")
        with self._lock:
            key = (platform, instance_id, item["base_url"])
            if token.strip():
                self._tokens[key] = token.strip()
            else:
                self._tokens.pop(key, None)
        return {"platform": platform, "instance_id": instance_id, "credential_ready": bool(self.token(platform, instance_id))}

    def public_settings(self) -> dict[str, Any]:
        instances = [{**item, "credential_ready": bool(self.token(item["platform"], item["instance_id"]))} for item in self.instances()]
        return {"platforms": [{"platform": p, "label": {"github": "GitHub", "gitee": "Gitee", "gitlab": "GitLab"}[p],
                               "default_instance_id": DEFAULT_INSTANCES[p], "credential_ready": bool(self.token(p))} for p in PLATFORMS], "instances": instances}

    def save(self, instance_id: str, name: str, base_url: str) -> dict[str, Any]:
        base = normalize_instance_url(base_url)
        self._validate_custom(instance_id, name, base)
        with self._lock:
            items = self.instances()
            if any(i["instance_id"] != instance_id and i["platform"] == "gitlab" and i["base_url"] == base for i in items):
                raise ValueError("instance URL is already registered")
            entry = {"platform": "gitlab", "instance_id": instance_id, "name": name.strip(), "base_url": base, "built_in": False}
            _, bindings = self._settings()
            bindings.setdefault(instance_id, self._environment_bindings.get(instance_id, base))
            self._write([i for i in items if not i["built_in"] and i["instance_id"] != instance_id] + [entry], bindings)
            self._environment_bindings[instance_id] = bindings[instance_id]
            self._tokens = {k: v for k, v in self._tokens.items() if k[1] != instance_id or k[2] == base}
        return {**entry, "credential_ready": bool(self.token("gitlab", instance_id))}

    def delete(self, instance_id: str) -> None:
        item = self.get("gitlab", instance_id)
        if item["built_in"]:
            raise ValueError("built-in instances cannot be deleted")
        with self._lock:
            _, bindings = self._settings()
            self._write([i for i in self.instances() if not i["built_in"] and i["instance_id"] != instance_id], bindings)
            self._tokens = {k: v for k, v in self._tokens.items() if k[1] != instance_id}

    @staticmethod
    def _validate_custom(instance_id: str, name: str, base_url: str) -> None:
        validate_instance_id(instance_id)
        if instance_id in DEFAULT_INSTANCES.values() or not isinstance(name, str) or not 1 <= len(name.strip()) <= 100 or any(ord(c) < 32 for c in name):
            raise ValueError("custom instance ID or name is invalid")
        if normalize_instance_url(base_url) != base_url:
            raise ValueError("instance URL is not canonical")

    def _safe_path(self) -> None:
        if self.path is None:
            raise ValueError("instance settings require a workspace")
        for candidate in (self.path, *self.path.parents):
            if candidate.is_symlink() or (getattr(candidate, "is_junction", lambda: False)()):
                raise ValueError("instance settings path is unsafe")

    def _write(self, instances: list[dict[str, Any]], bindings: dict[str, str]) -> None:
        self._safe_path()
        assert self.path is not None
        self.path.parent.mkdir(parents=True, exist_ok=True)
        partial = self.path.with_name(f"{self.path.name}.{uuid4().hex}.partial")
        try:
            with partial.open("x", encoding="utf-8") as handle:
                json.dump({"schema_version": 1, "instances": instances, "environment_bindings": bindings}, handle, ensure_ascii=False, indent=2)
                handle.write("\n")
            self._safe_path()
            partial.replace(self.path)
        finally:
            partial.unlink(missing_ok=True)
