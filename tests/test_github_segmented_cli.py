import json
from hashlib import sha256
from urllib.parse import parse_qs, urlsplit

import pytest

from project_health.analytics.metrics import calculate_metrics
from project_health.ingestion import cli
from project_health.ingestion import github_segmented_run
from project_health.ingestion.github_client import GitHubApiError, GitHubClient
from project_health.ingestion.github_segmented_run import load_segmented_plan
from project_health.ingestion.collector import CollectionRequest
from project_health.processing.normalizer import process_run
from project_health.storage.mysql_monthly_sources import prepare_bundle
from project_health.storage.raw_monthly_partitions import create_raw_monthly_projection, reconstruct_raw_file

START = "2025-01-01T00:00:00Z"
END = "2025-02-01T00:00:00Z"
ANCHOR = "a" * 40
SHA = "b" * 40
STAMP = "2025-01-15T00:00:00Z"


class FakeClient(GitHubClient):
    calls = []
    fail = False

    def __init__(self, *, base_url, token):
        super().__init__(base_url=base_url, token=token)
        assert base_url == "https://api.github.com" and token is None

    def get_json(self, path):
        self.calls.append(path)
        return {"id": 42, "full_name": "owner/repo", "private": False}

    def _request_json(self, url, *, opener=None):
        self.calls.append(url)
        if self.fail:
            raise GitHubApiError("secret-token https://example.invalid/private", status=429)
        assert parse_qs(urlsplit(url).query)["sha"] == [ANCHOR]
        return [{"sha": SHA, "commit": {"committer": {"date": STAMP}}}], {}


@pytest.fixture
def sample(tmp_path, monkeypatch):
    FakeClient.calls = []
    FakeClient.fail = False
    monkeypatch.setattr(cli, "GitHubClient", FakeClient)
    monkeypatch.setattr(cli, "load_dotenv", lambda *a, **k: pytest.fail("must not load dotenv"))
    reference = f"{SHA}\t{STAMP}\n".encode()
    (tmp_path / "reference.tsv").write_bytes(reference)
    plan = {"schema_version": 1, "repository": "owner/repo", "repository_id": "42",
            "window_start": START, "window_end_exclusive": END, "anchor": ANCHOR,
            "segment_ends": [END], "reference": {"path": "reference.tsv", "sha256": sha256(reference).hexdigest()}}
    plan_path = tmp_path / "plan.json"
    plan_path.write_text(json.dumps(plan), encoding="utf-8")
    output = tmp_path / "raw"
    args = ["--repo", "owner/repo", "--since", "2025-01-01", "--until", "2025-01-31",
            "--output-dir", str(output), "--segmented-commits-plan", str(plan_path)]
    return plan, plan_path, output, args


def test_cli_publishes_verified_partial_run_and_processes(sample, tmp_path, capsys):
    _, _, output, args = sample
    assert cli.main(args) == 0
    assert "partial: only Commits verified" in capsys.readouterr().out
    repository = next(output.iterdir())
    runs = [p for p in repository.iterdir() if not p.name.startswith(".")]
    assert len(runs) == 1
    raw = runs[0]
    manifest = json.loads((raw / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["schema_version"] == 2 and manifest["status"] == "partial_failure"
    assert manifest["repository_identity"]["remote_id"] == "42"
    assert repository.name == manifest["repository_identity"]["repository_id"]
    assert manifest["resources"]["commits"]["status"] == "complete"
    assert all(manifest["resources"][key]["status"] == "unavailable" for key in
               ("issues", "pull_requests", "contributors", "releases"))
    processed = process_run(raw, tmp_path / "processed")
    curated = calculate_metrics(processed, tmp_path / "curated")
    assert (curated / "summary.json").is_file()
    projection = create_raw_monthly_projection(raw, tmp_path / "projection")
    assert reconstruct_raw_file(projection, "commits") == (raw / "commits.jsonl").read_bytes()
    stage = tmp_path / "bundle"
    stage.mkdir()
    catalog = prepare_bundle(raw, processed, curated, stage)
    assert catalog["repository_identity"] == manifest["repository_identity"]


@pytest.mark.parametrize("mutation", ["repository", "id", "window", "segments", "anchor", "reference", "extra"])
def test_invalid_plans_never_contact_api(sample, mutation):
    plan, plan_path, output, args = sample
    if mutation == "repository": plan["repository"] = "other/repo"
    if mutation == "id": plan["repository_id"] = "042"
    if mutation == "window": plan["window_start"] = "2024-12-31T00:00:00Z"
    if mutation == "segments": plan["segment_ends"] = [END, END]
    if mutation == "anchor": plan["anchor"] = "A" * 40
    if mutation == "reference": plan["reference"]["sha256"] = "0" * 64
    if mutation == "extra": plan["other"] = True
    plan_path.write_text(json.dumps(plan), encoding="utf-8")
    assert cli.main(args) == 1
    assert FakeClient.calls == [] and not output.exists()


@pytest.mark.parametrize("option", ["--public-commit-pages", "--pr-merge-history", "--issue-history", "--page-resume-v2", "--resume-commit-run"])
def test_conflicting_modes_fail_before_api(sample, option):
    _, _, output, args = sample
    with pytest.raises(SystemExit):
        cli.main(args + [option] + (["unused"] if option == "--resume-commit-run" else []))
    assert FakeClient.calls == [] and not output.exists()


def test_failure_is_redacted_and_retry_uses_new_attempt(sample, capsys):
    _, _, output, args = sample
    FakeClient.fail = True
    assert cli.main(args) == 1
    error = capsys.readouterr().err
    assert "secret-token" not in error and "example.invalid" not in error
    assert "HTTP 429" in error
    parent = next(output.iterdir())
    assert all(p.name.startswith(".") for p in parent.iterdir())
    FakeClient.fail = False
    assert cli.main(args) == 0
    assert len([p for p in parent.iterdir() if not p.name.startswith(".")]) == 1


def test_duplicate_json_keys_are_rejected(sample):
    _, plan_path, _, _ = sample
    plan_path.write_text('{"schema_version":1,"schema_version":1}', encoding="utf-8")
    request = CollectionRequest.from_strings(repo="owner/repo", since="2025-01-01", until="2025-01-31")
    with pytest.raises(ValueError):
        load_segmented_plan(plan_path, request)


def test_deep_json_is_rejected_without_request(sample, capsys):
    _, plan_path, output, args = sample
    plan_path.write_text("[" * 2000 + "]" * 2000, encoding="utf-8")
    assert cli.main(args) == 1
    assert "plan could not be validated" in capsys.readouterr().err
    assert not FakeClient.calls and not output.exists()


@pytest.mark.parametrize("tamper", ["output", "archive", "proof", "identity"])
def test_tampered_result_never_publishes(sample, monkeypatch, tamper):
    _, _, output, args = sample
    original = github_segmented_run.collect_segmented_commits

    def produce(*a, **kw):
        result = original(*a, **kw)
        target = a[1]
        if tamper == "output":
            (target / "commits.jsonl").write_bytes(b"corrupt\n")
        elif tamper == "archive":
            next((target / "commit-pages").iterdir()).write_bytes(b"{}")
        elif tamper == "proof":
            (target / "proof.json").write_text("{}", encoding="utf-8")
        else:
            result.repository_detail["id"] = 43
        return result

    monkeypatch.setattr(github_segmented_run, "collect_segmented_commits", produce)
    assert cli.main(args) == 1
    assert all(p.name.startswith(".") for p in next(output.iterdir()).iterdir())


def test_proof_size_limit_rejects_then_permits_new_attempt(sample, monkeypatch):
    _, _, output, args = sample
    monkeypatch.setattr(github_segmented_run, "_PROOF_LIMIT", 2)
    assert cli.main(args) == 1
    assert all(p.name.startswith(".") for p in next(output.iterdir()).iterdir())
    monkeypatch.setattr(github_segmented_run, "_PROOF_LIMIT", 4 * 1024 * 1024)
    assert cli.main(args) == 0


def test_proof_reader_has_independent_limit(tmp_path):
    proof = tmp_path / "proof"
    proof.write_bytes(b"x" * (1024 * 1024 + 1))
    assert len(github_segmented_run._bounded_file(proof, github_segmented_run._PROOF_LIMIT)) == 1024 * 1024 + 1
    proof.write_bytes(b"x" * (github_segmented_run._PROOF_LIMIT + 1))
    with pytest.raises(ValueError):
        github_segmented_run._bounded_file(proof, github_segmented_run._PROOF_LIMIT)
