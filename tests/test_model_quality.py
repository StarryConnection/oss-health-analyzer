"""Research diagnostics and frozen design contracts; only synthetic fixtures."""
from datetime import datetime, timezone
import json

import pytest

from scripts.evaluate_model_quality import DEVELOPMENT, VALIDATION, month_offset, study_design, write_new


def test_design_has_group_and_time_separation():
    result = study_design(datetime(2026, 10, 19, tzinfo=timezone.utc))
    assert not set(DEVELOPMENT) & set(VALIDATION)
    assert result["development"]["start"] == "2024-10"
    assert result["development"]["end"] == "2025-09"
    assert result["validation"]["history_start"] == "2025-07"
    assert result["validation"]["start"] == "2025-10"
    assert result["validation"]["end"] == "2026-09"
    assert result["reference_status"].startswith("pending")
    assert result["research"]["score_variants"] == 9
    assert result["collection"]["total_soft_seconds"] == 5400


def test_month_offset_handles_year_boundary():
    assert month_offset("2026-01", -1) == "2025-12"
    assert month_offset("2025-12", 1) == "2026-01"


def test_new_research_output_cannot_replace_existing(tmp_path):
    path = tmp_path / "report.json"
    write_new(path, {"status": "pending"})
    with pytest.raises(ValueError):
        write_new(path, {"status": "passed"})
    assert json.loads(path.read_text())["status"] == "pending"


def test_invalid_json_never_leaves_a_partial_report(tmp_path):
    path = tmp_path / "invalid.json"
    with pytest.raises(ValueError):
        write_new(path, {"value": float("nan")})
    assert not path.exists()
