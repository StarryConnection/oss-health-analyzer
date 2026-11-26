"""Explicit fixed-head GitHub Commit collection with independently supplied reference.

This backend entry point is intentionally separate from normal collection.  A
failed attempt remains an incomplete private directory; retry in a new one.
The reference binds the results but does not authenticate its own origin.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta
from hashlib import sha256
import json
from pathlib import Path
from urllib.parse import quote

from project_health.commit_time import COMMITTED_TIME, GITHUB_SEGMENTED_COMMITS, github_committer_timestamp, github_timestamp
from project_health.ingestion.github_archived_pages import _MAX_PAGE_BYTES
from project_health.ingestion.github_client import GitHubClient
from project_health.ingestion.github_commit_segments import (
    PAGE_DIRECTORY, REFERENCE_FILE, _MAX_OUTPUT_BYTES, _MAX_PAGES, _MAX_RECORDS,
    _SHA, _stamp, _utc, rebuild_commit_segments, validate_commit_segments,
)
from project_health.platforms import validate_repository_identity


@dataclass(frozen=True)
class SegmentedCommitResult:
    proof: dict
    fetched: int
    repository_detail: dict


class _RecordingClient(GitHubClient):
    """Use the given transport while retaining exactly the replayable fields."""

    def __init__(self, client):
        super().__init__(base_url=client.base_url, token=client.token)
        self.client = client
        self.last = None

    def _request_json(self, url, *, opener=None):
        payload, headers = self.client._request_json(url, opener=opener)
        get_all = getattr(headers, "get_all", None)
        values = get_all("Link") if callable(get_all) else None
        if values is not None:
            if not isinstance(values, list) or any(not isinstance(v, str) for v in values):
                raise ValueError("invalid Link headers")
            link = ",".join(values)
        else:
            link = headers.get("Link") or ""
        self.last = {"url": url, "payload": payload, "headers": {"Link": link}}
        return payload, headers


def collect_segmented_commits(client, target_dir, *, identity, window_start,
                              window_end_exclusive, segment_ends, anchor,
                              reference_bytes, max_pages=100, cancel_check=None):
    """Collect into a new directory, returning proof, fetched count and identity.

    ``identity`` is a canonical public GitHub repository identity.  The caller
    supplies independently prepared UTF-8 ``sha<TAB>UTC timestamp`` bytes and
    contiguous segment end timestamps; no reference is inferred from responses.
    Each retry requires a fresh target.  The atomically published proof.json is
    the completion marker; commits.jsonl alone does not indicate success.  This
    is not a resumable page-checkpoint interface.
    """
    source = validate_repository_identity(identity)
    if (source["platform"], source["instance_url"], source["visibility"]) != (
        "github", "https://github.com", "public"
    ) or client.base_url != "https://api.github.com":
        raise ValueError("segmented collection requires public official GitHub")
    repo, repo_id = source["path"], source["remote_id"]
    if not isinstance(anchor, str) or not _SHA.fullmatch(anchor):
        raise ValueError("invalid fixed commit anchor")
    if type(max_pages) is not int or not 1 <= max_pages <= _MAX_PAGES:
        raise ValueError("invalid page limit")
    start, end = _utc(window_start), _utc(window_end_exclusive)
    if start >= end or start.year < 1970 or end.year >= 2100:
        raise ValueError("invalid collection window")
    if not isinstance(segment_ends, (list, tuple)) or not segment_ends or len(segment_ends) > _MAX_PAGES:
        raise ValueError("invalid segment ends")
    previous = start
    for value in segment_ends:
        stop = _utc(value)
        if not previous < stop <= end:
            raise ValueError("invalid segment boundary")
        previous = stop
    if previous != end:
        raise ValueError("segments do not cover window")
    if not isinstance(reference_bytes, bytes) or len(reference_bytes) > 64 * 1024 * 1024:
        raise ValueError("invalid independent reference")
    expected = {}
    for line in reference_bytes.decode("utf-8").splitlines():
        fields = line.split("\t")
        if len(fields) != 2 or not _SHA.fullmatch(fields[0]):
            raise ValueError("invalid reference record")
        moment = _utc(fields[1])
        if fields[0] in expected or not start <= moment < end or len(expected) >= _MAX_RECORDS:
            raise ValueError("invalid reference record")
        expected[fields[0]] = moment

    target = Path(target_dir)
    target.mkdir()  # no implicit parent creation, no replacement of an earlier attempt
    (target / PAGE_DIRECTORY).mkdir()
    (target / REFERENCE_FILE).write_bytes(reference_bytes)
    if cancel_check is not None and cancel_check():
        raise ValueError("segmented collection cancelled")
    detail = client.get_json(f"/repos/{quote(repo.split('/')[0], safe='')}/{quote(repo.split('/')[1], safe='')}")
    if (type(detail.get("id")) is not int or str(detail["id"]) != repo_id or detail.get("full_name") != repo
            or detail.get("private") is not False):
        raise ValueError("current public repository identity differs")
    repository_detail = {"id": detail["id"], "full_name": repo, "private": False}
    if github_timestamp(detail.get("created_at")) is not None:
        repository_detail["created_at"] = detail["created_at"]
    recording = _RecordingClient(client)
    descriptor_segments = []
    remaining = dict(expected)
    digest, byte_count, fetched, page_count = sha256(), 0, 0, 0
    output = target / ".commits.pending"
    with output.open("xb") as out:
        for index, value in enumerate(segment_ends, 1):
            stop = _utc(value)
            digests = []
            pages = recording.stream_pages(
                f"/repos/{repo}/commits",
                params={"sha": anchor, "per_page": 100, "since": _stamp(start - timedelta(seconds=1)), "until": _stamp(stop)},
                max_pages=max_pages, pagination_alias=f"/repositories/{repo_id}/commits",
            )
            pages = iter(pages)
            while True:
                if cancel_check is not None and cancel_check():
                    raise ValueError("segmented collection cancelled")
                try:
                    page = next(pages)
                except StopIteration:
                    break
                if page_count >= _MAX_PAGES:
                    raise ValueError("too many pages")
                archive = json.dumps(recording.last, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")
                if len(archive) > _MAX_PAGE_BYTES or len(page["records"]) > 100:
                    raise ValueError("GitHub page exceeds archive limit")
                digests.append(sha256(archive).hexdigest())
                page_count += 1
                (target / PAGE_DIRECTORY / f"{index:04d}-{len(digests):04d}.json").write_bytes(archive)
                fetched += len(page["records"])
                for record in page["records"]:
                    moment, commit = github_committer_timestamp(record), record.get("sha")
                    if moment is None or not isinstance(commit, str) or not _SHA.fullmatch(commit):
                        raise ValueError("invalid archived commit")
                    if not start <= moment < stop:
                        continue
                    if remaining.pop(commit, None) != moment:
                        raise ValueError("commit differs from independent reference")
                    line = json.dumps(record, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8") + b"\n"
                    byte_count += len(line)
                    if byte_count > _MAX_OUTPUT_BYTES:
                        raise ValueError("commit output exceeds limit")
                    digest.update(line)
                    out.write(line)
            descriptor_segments.append({"end_exclusive": value, "page_sha256": digests})
            start = stop
    if remaining:
        raise ValueError("independent reference contains missing commits")
    proof = {"source": GITHUB_SEGMENTED_COMMITS, "schema_version": 1,
             "request": {"repository_id": repo_id, "repository_path": repo,
                         "commit_time_basis": COMMITTED_TIME, "anchor": anchor,
                         "window_start": window_start, "window_end_exclusive": window_end_exclusive},
             "segments": descriptor_segments, "reference_sha256": sha256(reference_bytes).hexdigest(),
             "output_sha256": digest.hexdigest(), "byte_count": byte_count, "record_count": len(expected)}
    validate_commit_segments(proof, identity=source)

    def read_evidence(relative, limit, expected_digest):
        data = (target / relative).read_bytes()
        if len(data) > limit or sha256(data).hexdigest() != expected_digest:
            raise ValueError("archived evidence changed")
        return data

    with (target / ".replay.pending").open("x+b") as replay:
        replayed_fetched = rebuild_commit_segments(proof, read_evidence, replay)
        if replayed_fetched != fetched:
            raise ValueError("archive replay disagrees with output")
    (target / ".replay.pending").unlink()
    if cancel_check is not None and cancel_check():
        raise ValueError("segmented collection cancelled")
    proof_pending = target / ".proof.pending"
    with proof_pending.open("x", encoding="utf-8") as handle:
        json.dump(proof, handle, ensure_ascii=False, separators=(",", ":"))
    if cancel_check is not None and cancel_check():
        raise ValueError("segmented collection cancelled")
    output.replace(target / "commits.jsonl")
    if cancel_check is not None and cancel_check():
        raise ValueError("segmented collection cancelled")
    proof_pending.replace(target / "proof.json")
    return SegmentedCommitResult(proof=proof, fetched=fetched, repository_detail=repository_detail)
