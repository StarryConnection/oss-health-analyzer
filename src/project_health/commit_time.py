"""Explicit v2 Commit time semantics; absence preserves the legacy contract."""
from __future__ import annotations

from collections.abc import Mapping
from typing import Any

LEGACY_COMMIT_TIME = "authored_with_committer_fallback"
COMMITTED_TIME = "committed_at"
COMMITTED_TIME_FIELDS = {"gitee": "commit.committer.date", "gitlab": "committed_date"}


def validate_commit_time_basis(
    document: Mapping[str, Any],
    collection: Mapping[str, Any],
    platform: str | None = None,
) -> str:
    """Reject missing/new-marker contradictions without relabeling old data."""
    if not isinstance(collection, Mapping):
        raise ValueError("Commit collection evidence is invalid")
    field = collection.get("time_field")
    if "commit_time_basis" not in document:
        if field in COMMITTED_TIME_FIELDS.values():
            raise ValueError("committed Commit time field requires an explicit basis")
        return LEGACY_COMMIT_TIME
    basis = document["commit_time_basis"]
    if not isinstance(basis, str) or basis not in {COMMITTED_TIME, LEGACY_COMMIT_TIME}:
        raise ValueError("Commit time basis is unsupported")
    if basis == COMMITTED_TIME:
        if platform is None:
            raise ValueError("committed Commit time basis requires platform identity")
        allowed = (COMMITTED_TIME_FIELDS.get(platform),)
        if field is None or field not in allowed:
            raise ValueError("Commit time basis does not match the platform time field")
    elif field in COMMITTED_TIME_FIELDS.values():
        raise ValueError("legacy Commit time basis conflicts with committed time field")
    return basis
