from __future__ import annotations

from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
from typing import Any

import pytest

import project_health.analytics.candidate_health as candidate_health
from project_health.analytics.candidate_health import candidate_signature_material
from test_candidate_api import _write_v1_candidate_run


def _canonical_json(value: Any) -> str:
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    )


def test_candidate_signature_material_uses_the_legacy_canonical_payload_without_mutation(
    tmp_path: Path,
) -> None:
    run_dir = _write_v1_candidate_run(tmp_path / "curated")
    path = run_dir / "health-candidate-v1.json"
    original_bytes = path.read_bytes()
    document = json.loads(original_bytes)
    original = deepcopy(document)

    material = candidate_signature_material(document)

    assert set(material) == {"version", "model", "periods"}
    assert material["version"] == 1
    assert material["model"] == _canonical_json(document["model"])
    assert sha256(material["model"].encode("utf-8")).hexdigest() == document["candidate"][
        "parameter_signature"
    ]
    assert set(material["periods"]) == {period["period"] for period in document["periods"]}
    for period in document["periods"]:
        payload = deepcopy(period)
        payload["evidence"].pop("period_signature")
        text = material["periods"][period["period"]]
        assert text == _canonical_json(payload)
        assert sha256(text.encode("utf-8")).hexdigest() == period["evidence"]["period_signature"]
    assert document == original
    assert path.read_bytes() == original_bytes


def test_candidate_signature_material_enforces_total_utf8_byte_limit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    run_dir = _write_v1_candidate_run(tmp_path / "curated")
    document = json.loads((run_dir / "health-candidate-v1.json").read_text(encoding="utf-8"))
    document["periods"][0]["period_start"] = "界" * 100
    material = candidate_signature_material(document)
    texts = [material["model"], *material["periods"].values()]
    character_count = sum(len(text) for text in texts)
    utf8_byte_count = sum(len(text.encode("utf-8")) for text in texts)
    assert character_count < utf8_byte_count

    # The transport limit is measured over all raw material strings in UTF-8 bytes.
    monkeypatch.setattr(
        candidate_health,
        "_SIGNATURE_MATERIAL_MAX_BYTES",
        (character_count + utf8_byte_count) // 2,
    )
    with pytest.raises(candidate_health.CandidateHealthError, match="signature material exceeds"):
        candidate_signature_material(document)
