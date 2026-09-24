"""Run the Spark metrics materialization CLI from the Spark client container."""

from __future__ import annotations

import sys

sys.path.insert(0, "/workspace/src")

from project_health.bigdata.spark_metrics_cli import main


if __name__ == "__main__":
    raise SystemExit(main())
