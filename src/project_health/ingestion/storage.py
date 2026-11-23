"""Local JSONL and manifest storage for collection runs."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable


class RunStorage:
    """Write one collection run into its own UTC-timestamped directory."""

    def __init__(self, run_dir: Path) -> None:
        self.run_dir = run_dir

    @classmethod
    def create(cls, output_dir: Path, owner: str, repo: str) -> "RunStorage":
        repository_dir = output_dir / f"{owner}__{repo}"
        run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        run_dir = repository_dir / run_id
        run_dir.mkdir(parents=True, exist_ok=False)
        return cls(run_dir)

    def write_jsonl(self, filename: str, records: Iterable[dict[str, Any]]) -> int:
        """Write records atomically; leave ``.partial`` for failed runs."""
        return self.write_jsonl_lines(
            filename,
            (json.dumps(record, ensure_ascii=False, separators=(",", ":")).encode("utf-8") + b"\n" for record in records),
        )

    def write_jsonl_lines(self, filename: str, lines: Iterable[bytes]) -> int:
        """Atomically write complete, encoded JSONL records."""
        target = self.run_dir / filename
        partial = target.with_suffix(f"{target.suffix}.partial")
        count = 0

        with partial.open("wb") as handle:
            for line in lines:
                handle.write(line)
                count += 1

        partial.replace(target)
        return count

    def write_manifest(self, manifest: dict[str, Any]) -> None:
        """Atomically update the run manifest."""

        target = self.run_dir / "manifest.json"
        partial = target.with_suffix(".json.partial")
        with partial.open("w", encoding="utf-8", newline="\n") as handle:
            json.dump(manifest, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        partial.replace(target)
