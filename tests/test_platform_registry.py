from __future__ import annotations

import json
from pathlib import Path

import pytest

from project_health.application import preflight_analysis
from project_health.application.platform_registry import PlatformRegistry
from project_health.platforms import normalize_instance_url, repository_identity, validate_repository_identity


def test_identity_is_instance_scoped_and_survives_rename():
    old = repository_identity("gitlab", "https://lab.example:443/git/", "00031", "group/sub/demo", "private")
    renamed = repository_identity("gitlab", "https://lab.example/git", 31, "new/demo", "internal")
    other = repository_identity("gitlab", "https://other.example/git", 31, "group/sub/demo", "private")
    assert old["repository_id"] == renamed["repository_id"] != other["repository_id"]
    assert old["remote_id"] == "31" and old["instance_url"] == "https://lab.example/git"
    assert validate_repository_identity(old) == old
    with pytest.raises(ValueError):
        validate_repository_identity({**old, "repository_id": other["repository_id"]})


@pytest.mark.parametrize("url", ["http://lab.example", "https://u:p@lab.example", "https://lab.example?", "https://lab.example/#", "https://lab.example/a/../b", "https://lab.example/a//b", "https://lab.example/%2f", "https://lab.example.:443", "https://lab.example:0"])
def test_instance_rejects_ambiguous_or_unsecured_urls(url):
    with pytest.raises(ValueError):
        normalize_instance_url(url)


def test_environment_destination_survives_restart_and_delete_recreate(tmp_path, monkeypatch):
    monkeypatch.setenv("GITLAB_TOKEN_LAB_ONE", "test-env-secret")
    registry = PlatformRegistry(tmp_path)
    registry.save("lab-one", "Lab one", "https://lab.example/git")
    assert registry.token("gitlab", "lab-one") == "test-env-secret"
    registry.set_token("gitlab", "lab-one", "test-session-secret")
    registry.save("lab-one", "Renamed", "https://new.example/git")
    assert registry.token("gitlab", "lab-one") is None
    restarted = PlatformRegistry(tmp_path)
    assert restarted.token("gitlab", "lab-one") is None
    restarted.delete("lab-one")
    PlatformRegistry(tmp_path).save("lab-one", "Recreated", "https://new.example/git")
    assert PlatformRegistry(tmp_path).token("gitlab", "lab-one") is None
    PlatformRegistry(tmp_path).save("lab-one", "Original", "https://lab.example/git")
    assert PlatformRegistry(tmp_path).token("gitlab", "lab-one") == "test-env-secret"
    settings = (tmp_path / "data/runtime/platform-instances.json").read_text(encoding="utf-8")
    assert "test-env-secret" not in settings and "test-session-secret" not in settings


def test_session_tokens_do_not_persist_or_cross_instances(tmp_path, monkeypatch):
    monkeypatch.delenv("GITLAB_TOKEN", raising=False)
    monkeypatch.delenv("GITLAB_TOKEN_OTHER", raising=False)
    registry = PlatformRegistry(tmp_path)
    registry.save("other", "Other", "https://other.example")
    assert registry.set_token("gitlab", "gitlab-com", "session-secret")["credential_ready"]
    assert registry.token("gitlab", "other") is None
    assert PlatformRegistry(tmp_path).token("gitlab") is None
    assert "session-secret" not in json.dumps(registry.public_settings())
    assert not registry.set_token("gitlab", "gitlab-com", "")["credential_ready"]


def test_legacy_instance_settings_keep_original_environment_scope(tmp_path, monkeypatch):
    registry = PlatformRegistry(tmp_path)
    registry.path.parent.mkdir(parents=True)
    registry.path.write_text(json.dumps({"schema_version": 1, "instances": [{"platform": "gitlab", "instance_id": "old-lab", "name": "Old", "base_url": "https://old.example", "built_in": False}]}), encoding="utf-8")
    monkeypatch.setenv("GITLAB_TOKEN_OLD_LAB", "old-secret")
    registry = PlatformRegistry(tmp_path)
    assert registry.token("gitlab", "old-lab") == "old-secret"
    registry.save("old-lab", "New", "https://new.example")
    assert PlatformRegistry(tmp_path).token("gitlab", "old-lab") is None


def test_retry_plan_cannot_rebind_changed_instance(tmp_path):
    registry = PlatformRegistry(tmp_path)
    registry.save("lab", "Lab", "https://lab.example")
    plan = preflight_analysis(["group/sub/demo"], "2025-01-01", "2025-01-31", platform="gitlab", instance_id="lab", instance_url="https://lab.example")
    assert registry.check_plan(plan)["base_url"] == plan.instance_url
    registry.save("lab", "New", "https://new.example")
    with pytest.raises(ValueError, match="address has changed"):
        PlatformRegistry(tmp_path).check_plan(plan)


def test_instance_config_duplicate_keys_and_unknown_fields_are_rejected(tmp_path):
    registry = PlatformRegistry(tmp_path)
    registry.path.parent.mkdir(parents=True)
    for value in ('{"schema_version":1,"schema_version":1,"instances":[]}', '{"schema_version":1,"instances":[],"token":"secret"}'):
        registry.path.write_text(value, encoding="utf-8")
        with pytest.raises(ValueError, match="configuration is invalid"):
            PlatformRegistry(tmp_path)
