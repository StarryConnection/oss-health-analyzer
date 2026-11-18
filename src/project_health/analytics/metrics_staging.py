"""Names reserved for incomplete monthly metrics publications."""

import re

METRICS_STAGING_PREFIX = "!metrics-stage-"
_METRICS_STAGING_NAME = re.compile(r"^!metrics-stage-[a-f0-9]{8}$")


def is_metrics_staging_name(name: str) -> bool:
    return _METRICS_STAGING_NAME.fullmatch(name) is not None
