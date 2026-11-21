"""CLI adapter for an explicit month-to-curated-run selection."""
from __future__ import annotations

import json
from pathlib import Path
import sys

from .proposal_fixed_trend import _month
from .proposal_history_basis import _READ_ERRORS, _read_config


def export_monthly_trend(sources_config: Path, config: Path, history_config: Path | None, expected_sha256: str | None) -> int:
    try:
        raw = _read_config(sources_config)
        if not isinstance(raw, dict) or not raw:
            raise ValueError("monthly sources must be a nonempty object")
        sources = {}
        for period, value in raw.items():
            _month(period)
            if not isinstance(value, str) or not Path(value).is_absolute():
                raise ValueError("absolute run paths are required")
            sources[period] = Path(value)
        if history_config is None:
            from .proposal_curated_trend import evaluate_curated_trend
            result = evaluate_curated_trend(sources, _read_config(config))
        else:
            from .proposal_history_basis import evaluate_trend_with_history
            result = evaluate_trend_with_history(sources, _read_config(config), _read_config(history_config), expected_sha256)
        print(json.dumps(result, ensure_ascii=True, allow_nan=False, indent=2))
    except _READ_ERRORS:
        message = ("Historical trend export failed: invalid source, coverage, cutoff or basis digest."
                   if history_config is not None else
                   "Curated trend export failed: invalid configuration, source or coverage.")
        print(message, file=sys.stderr)
        return 1
    return 0
