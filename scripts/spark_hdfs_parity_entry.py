"""Run the existing parity CLI from the official Spark container."""

from __future__ import annotations

import sys

sys.path.insert(0, "/workspace/src")

from project_health.bigdata.spark_cli import main


if __name__ == "__main__":
    raise SystemExit(main())
