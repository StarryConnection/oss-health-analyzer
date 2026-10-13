# Offline platform health validation protocol

## Scope

`python -m project_health.analytics.platform_validation_cli` is an isolated,
read-only validation tool for explicitly selected curated repository-month
samples. It does not collect data, alter the existing annotation `prepare` or
`evaluate` commands, recalibrate a model, train a model, or read current model
configuration to reinterpret historical scores.

This implementation validates the shape and provenance of an evaluation
exercise. No real minimum sample size, stratum requirement, acceptance rule,
reference-quality rule, or model-tuning exposure audit has been approved. Every
report therefore carries `preconditions_status=research_preconditions_pending`,
`decision=not_assessed`, and `calibration_status=unvalidated`. A report can
only be `insufficient` or `draft`; this command never emits `passed` or an
evaluated result. The small synthetic workflow check exists only to exercise
the software path and is not a research threshold.

## Frozen study manifest

The input file must be named `study-manifest.json`. Its strict top-level
allowlist is:

```json
{
  "schema_version": 2,
  "kind": "platform-health-validation-study",
  "study_id": "study-0123456789abcdef",
  "protocol_version": "platform-validation-v1",
  "reference_version": "reference-bundle-v1",
  "window": {
    "start": "2024-01-01T00:00:00Z",
    "end_exclusive": "2024-02-01T00:00:00Z"
  },
  "split": {
    "split_version": 1,
    "assignment_version": "explicit-group-temporal-v1",
    "temporal_cutoff": "2024-01",
    "groups": {
      "<opaque SHA-256 group key>": "validation"
    }
  },
  "samples": [],
  "synthetic_fixture": true
}
```

`study_id` is an opaque `study-` prefix followed by 16–64 lowercase hex
characters. The window is UTC and half-open; both ends are first-of-month
midnight boundaries. Sample periods must be whole UTC months inside the
window. The tool evaluates only explicitly listed samples and never creates a
row for an omitted month.

The implementation caps the manifest at 1 MiB and 5,000 samples. The
reference file is capped at 16 MiB and 50,000 rows. Curated files are read
through the existing importer’s 16 MiB per-file limit.

Each sample has exactly `sample_id`, `repo`, `source_run_id`, `period`, and
`curated_schema_version`, plus `repository_identity` for schema 2. IDs use the
same safe ASCII run-name syntax as curated import (leading alphanumeric,
maximum 128 characters). A v2 identity must pass
`platforms.validate_repository_identity`; `repo` must equal its `path`. Its
opaque group key is SHA-256 over the stable platform, instance URL, remote ID,
and repository ID tuple. Path and visibility may change between snapshots but
do not create a different stable repository group. For v1, the group is
explicitly namespaced as a legacy `repo` path; the tool does not infer a
platform or merge v1 with v2. A study that mixes v1 and v2 is rejected until a
separate reviewed identity-mapping protocol exists.

The exact v2 group digest input is UTF-8
`v2\n<platform>\n<instance_url>\n<remote_id>\n<repository_id>`; v1 uses
`legacy-v1\n<repo>`. The digest is lowercase hexadecimal SHA-256. Duplicate
selection is checked on `(group_digest, period)`, so a second run for the same
stable identity and month is rejected. The digest appears only in the input
split map, never in the aggregate report.

The `split.groups` mapping must contain exactly the opaque group keys present
in `samples`, each assigned to `development` or `validation`. A group cannot
cross partitions. Development periods must precede the UTC monthly cutoff;
validation periods must be at or after it. One stable group-period may occur
only once, even if two different runs were supplied. The sample itself
selects the run; the tool never chooses a “latest” run.

Unknown fields, duplicate JSON keys, invalid IDs, invalid identities, repeated
sample IDs, duplicate repository-month samples, mixed v1/v2, or a time/group
split violation make the input invalid. The CLI returns nonzero and does not
write a report.

## Curated input and historical models

The selected run directory is derived only from the explicit curated root,
validated repository identity (or legacy v1 path), and safe `source_run_id`.
The tool reads only `summary.json`, `metrics.jsonl`, `health.json`, and the
optional `health-calibrated.json`; it does not accept a path in the study
manifest. Existing strict curated-import validators check schema, identities,
run IDs, metrics, health results, duplicate JSON keys, and file safety. Files
must be regular non-link files under the selected curated root.

Source completeness is taken from the validated summary source evidence. A
legacy v1 run without source evidence remains `unknown`. A v2 run is `full`
only when existing coverage validation says the requested window and resources
are complete; partial, unavailable, unknown, invalid-record, or partial-month
evidence is not promoted to full. The sample month must overlap the declared
source window; a partial-month overlap is reported separately and excluded
from scoring. Metrics row presence is counted independently from values: an
existing `0` remains a value, `null` is tracked, and a missing row is never
filled with zero.

Scores are read from their historical health documents. The complete embedded
model parameter object is validated using `HealthModelConfig.from_mapping`,
then canonicalized and hashed into a parameter signature. Legacy objects that
omit a field allowed by the old reader have an unknown parameter signature and
are not pooled with complete signatures. The current configuration file is
never loaded by this tool. Results are grouped by model, complete parameter
signature, and available component set. Paired model differences use only the
same eligible repository-month samples and matching component sets; different
parameter signatures remain separate groups. No cross-group ranking is
produced.

## Reference bundle

The optional reference file must be named `references.csv` and have this exact
header and order:

```text
sample_id,reference_status,reference_origin,expert_level,confidence,annotator_token
```

Rows refer only to sample IDs in the study. `reference_status` is `pending` or
`provided`. A pending row has blank values in every remaining column and may
not coexist with provided rows for the same sample. A provided row uses a
`HEALTH_LEVELS` value, a finite confidence from 0 to 1, and an opaque token of
the form `a-` plus 16 lowercase hex characters. Duplicate `(sample_id,
annotator_token)` pairs are invalid. Confidence is recorded but not used as a
vote weight.

For a real study, origins are self-declared as `independent_human` or
`ai_generated`; AI rows are counted for transparency but never used as
reference labels. For a synthetic fixture, only `synthetic_fixture` origin is
accepted. The report never includes sample IDs, tokens, labels per sample,
repository names/paths, remote IDs, annotation prose, or event data. The
self-declared origin is not proof of reviewer independence, which remains a
research precondition.

No file, no usable validation reference, an explicit `unknown`, an unresolved
tie, a missing prediction, and a missing metric row are separate conditions.
Only consensus labels in `healthy`, `stable`, `warning`, and `risk` enter
confusion matrices. Without usable references the report is `insufficient`,
and unsupported statistics stay `null`; the tool does not manufacture zero
scores.

## Report states and interpretation

The report schema is version 2. It contains aggregate cohort/coverage counts,
reference denominators, per-model parameter and component signatures,
confusion matrices, and paired-comparison summaries. It does not contain
sample-level predictions or reference rows. Confidence intervals are always
`null` with
`status=unavailable` and `reason_code=cluster_bootstrap_not_implemented`; no
independent-sample interval is substituted for a repository-clustered method.

`insufficient` means no usable validation reference/prediction denominator is
available. `draft` means a descriptive subset is available but the research
preconditions are unresolved. Either state can have `decision=not_assessed`;
neither is evidence that a platform is calibrated or that one model is
superior. Synthetic reports always set `synthetic_fixture=true`, remain
`not_assessed` and `unvalidated`, and may only exercise the workflow.

The synthetic regression suite exercises several isolation and missing-data
boundaries end to end. `test_v2_same_path_and_remote_id_from_different_instances_read_separately`
creates two GitLab curated directories with the same repository path and
remote ID but different instance URLs and repository IDs, reads each selected
run from its own repository-ID directory, and verifies that they remain two
groups. The resulting aggregate contains neither repository paths nor instance
URLs or repository identities. This is generated test data and directory
layout evidence, not a read of real repositories or a real calibration study.

`test_grouping_and_manifest_reject_identity_time_and_schema_leaks` checks both
directions of temporal leakage: a development sample at or after the cutoff
and a validation sample before the cutoff are rejected. The same test also
checks duplicate repository-month selection, invalid and mixed identity
schemas, and unsafe run IDs. `test_ai_annotations_are_countable_but_never_used_as_reference`
passes an AI-only reference bundle through the report path: the row is counted
for transparency, no validation consensus or model result is produced, and
the report remains `insufficient`, `not_assessed`, and `unvalidated`.

An absent `references.csv` and an explicit `pending` row are both insufficient
when they provide no usable consensus, but they are distinguishable in report
counts and limitations. `explicit_pending_row_count` counts only rows actually
marked `pending`; it is zero when the bundle is absent and one in the synthetic
explicit-pending case. `pending_validation_sample_count` instead counts
validation samples with no eligible consensus record, so it can include a
missing bundle, a pending row, or an AI-only sample. The report records an
absent file with `reference_bundle_missing`, explicit pending rows with
`pending_reference_rows_present`, and AI-only rows with
`provided_ai_annotation_count` plus `ai_annotations_excluded_from_reference`.
None of these conditions creates a zero reference score.
`test_missing_reference_is_insufficient_and_metric_null_is_not_zero` also
preserves the separate meanings of a numeric zero, a null metric, and a missing
metric row.

These regression checks establish implementation behavior only. They do not
provide real double-instance research evidence, human reference labels, or
time-split acceptance evidence for R4-09.

Every report records `research_preconditions_pending`, including at least:

- independent reference quality and adjudication have not been verified;
- minimum sample and platform/stratum thresholds are unfrozen;
- acceptance criteria are unfrozen;
- the confirmatory component-comparability policy is unfrozen; and
- model tuning exposure on the proposed holdout has not been audited.

## Command and output safety

```powershell
python -m project_health.analytics.platform_validation_cli `
  --study-manifest <study-manifest.json> `
  --curated-root <explicit curated directory> `
  [--references <references.csv>] `
  --output-file <new report.json>
```

The command is offline and does not load `.env`, contact platform APIs, collect
events, or write into curated data. It writes a report atomically only when the
destination does not already exist. A structurally valid `draft` or
`insufficient` report exits 0. Invalid input and write errors exit nonzero
with a fixed safe error code and no newly written report.

## Protocol limits still requiring research-owner decisions

Before real efficacy claims, the study owner must freeze the reference evidence
standard, annotator count/independence, disagreement adjudication, confidence
handling, platform/repository strata, minimum group and class counts, coverage
gates, split and tuning-exposure proof, uncertainty algorithm and thresholds,
and acceptance criteria. The current implementation deliberately does not
assume those values, train or recalibrate a model, or treat AI labels as human
gold.
