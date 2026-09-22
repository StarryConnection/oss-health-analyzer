"""Create deterministic thesis tables and SVG figures from a thesis package."""

from __future__ import annotations

from collections import defaultdict
import csv
from datetime import datetime, timezone
import hashlib
import html
import json
import math
import os
from pathlib import Path
import shutil
import tempfile
from typing import Any


REQUIRED_FILES = (
    "manifest.json",
    "repository_comparison.csv",
    "monthly_metrics.csv",
    "data_quality.csv",
    "model_evaluation.json",
)
FIGURE_NAMES = (
    "annual_scores.svg",
    "monthly_baseline_scores.svg",
    "annual_activity_counts.svg",
    "annotation_model_metrics.svg",
)
TABLE_NAMES = (
    "repository_comparison.md",
    "data_quality.md",
    "model_evaluation.md",
)


class ThesisArtifactsError(RuntimeError):
    """Raised when a thesis artifact package cannot be generated."""


def export_thesis_artifacts(package_dir: Path, output_dir: Path) -> Path:
    """Generate a derived, ignored package of thesis tables and SVG figures."""

    package_dir = Path(package_dir)
    output_dir = Path(output_dir)
    if output_dir.exists():
        raise ThesisArtifactsError("thesis artifact output already exists")
    source = _read_package(package_dir)
    output_dir.parent.mkdir(parents=True, exist_ok=True)
    temporary = Path(
        tempfile.mkdtemp(prefix=f".{output_dir.name}.", dir=output_dir.parent)
    )
    try:
        tables = temporary / "tables"
        figures = temporary / "figures"
        tables.mkdir()
        figures.mkdir()
        _write_tables(tables, source)
        _write_figures(figures, source)
        files = [
            f"tables/{name}" for name in TABLE_NAMES
        ] + [
            f"figures/{name}" for name in FIGURE_NAMES
        ]
        manifest = {
            "schema_version": 1,
            "status": "success",
            "provisional": True,
            "source_package_id": source["package_id"],
            "source_manifest_sha256": _sha256(package_dir / "manifest.json"),
            "source_files": [
                {
                    "name": name,
                    "sha256": _sha256(package_dir / name),
                }
                for name in REQUIRED_FILES
            ],
            "files": sorted(files),
            "generator": "project_health.analytics.thesis_artifacts",
            "generator_code_sha256": _sha256(Path(__file__)),
            "generated_at": _now(),
        }
        _write_json(temporary / "manifest.json", manifest)
        os.replace(temporary, output_dir)
    except Exception as exc:
        shutil.rmtree(temporary, ignore_errors=True)
        if isinstance(exc, ThesisArtifactsError):
            raise
        raise ThesisArtifactsError("unable to generate thesis artifacts") from exc
    return output_dir


def _read_package(package_dir: Path) -> dict[str, Any]:
    if not package_dir.is_dir():
        raise ThesisArtifactsError("source thesis package does not exist")
    paths = {name: package_dir / name for name in REQUIRED_FILES}
    if any(not path.is_file() for path in paths.values()):
        raise ThesisArtifactsError("source thesis package is incomplete")
    try:
        manifest = json.loads(paths["manifest.json"].read_text(encoding="utf-8"))
        comparison = list(_read_csv(paths["repository_comparison.csv"]))
        monthly = list(_read_csv(paths["monthly_metrics.csv"]))
        quality = list(_read_csv(paths["data_quality.csv"]))
        evaluation = json.loads(
            paths["model_evaluation.json"].read_text(encoding="utf-8")
        )
    except (OSError, json.JSONDecodeError, csv.Error) as exc:
        raise ThesisArtifactsError("source thesis package is unreadable") from exc
    if (
        not isinstance(manifest, dict)
        or manifest.get("schema_version") != 1
        or manifest.get("status") != "success"
        or manifest.get("provisional") is not True
    ):
        raise ThesisArtifactsError("source thesis package manifest is invalid")
    if not isinstance(evaluation, dict) or evaluation.get("provisional") is not True:
        raise ThesisArtifactsError("source model evaluation is invalid")
    package_id = manifest.get("comparison_id") or manifest.get("package_id")
    if not isinstance(package_id, str) or not package_id:
        raise ThesisArtifactsError("source thesis package has no logical identifier")
    if not comparison or not monthly or not quality:
        raise ThesisArtifactsError("source thesis package has no tabular data")
    return {
        "package_id": package_id,
        "comparison": comparison,
        "monthly": monthly,
        "quality": quality,
        "evaluation": evaluation,
    }


def _read_csv(path: Path) -> csv.DictReader:
    handle = path.open("r", encoding="utf-8-sig", newline="")
    try:
        rows = list(csv.DictReader(handle))
    finally:
        handle.close()
    return rows


def _write_tables(directory: Path, source: dict[str, Any]) -> None:
    comparison = sorted(source["comparison"], key=lambda row: row["repo"])
    quality = sorted(
        source["quality"], key=lambda row: (row["repo"], row["year"])
    )
    evaluation = source["evaluation"]
    comparison_lines = [
        "# 仓库年度分数与排名",
        "",
        "|仓库|baseline 2024|baseline 2025|baseline 分数差|baseline 排名变化|calibrated 2024|calibrated 2025|calibrated 分数差|",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for row in comparison:
        comparison_lines.append(
            "|{repo}|{b24}|{b25}|{bd}|{br}|{c24}|{c25}|{cd}|".format(
                repo=row["repo"],
                b24=row["baseline_score_2024"],
                b25=row["baseline_score_2025"],
                bd=row["baseline_score_delta"],
                br=row["baseline_rank_change"],
                c24=row["calibrated_score_2024"],
                c25=row["calibrated_score_2025"],
                cd=row["calibrated_score_delta"],
            )
        )
    comparison_lines.extend(
        [
            "",
            "排名变化定义为 2025 年排名减去 2024 年排名；负数表示排名上升。",
            "分数是当前候选模型在有限样本上的描述性结果，不代表绝对健康程度。",
        ]
    )
    _write_text(directory / "repository_comparison.md", "\n".join(comparison_lines))

    quality_lines = [
        "# 数据质量摘要",
        "",
        "|仓库|年度|无效|重复|跳过|窗口外关闭|窗口外合并|月份|Commit|Issue|PR|Contributor|Release|警告|",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|",
    ]
    for row in quality:
        quality_lines.append(
            "|{repo}|{year}|{invalid}|{duplicates}|{skipped}|{close}|{merge}|{periods}|{commit}|{issue}|{pr}|{contributor}|{release}|{warnings}|".format(
                repo=row["repo"],
                year=row["year"],
                invalid=row["processing_invalid"],
                duplicates=row["processing_duplicates"],
                skipped=row["processing_skipped"],
                close=row["out_of_window_close_events"],
                merge=row["out_of_window_merge_events"],
                periods=row["period_count"],
                commit=row["commit_records"],
                issue=row["issue_records"],
                pr=row["pull_request_records"],
                contributor=row["contributor_records"],
                release=row["release_records"],
                warnings=row["warnings"] or "无",
            )
        )
    quality_lines.extend(
        [
            "",
            "空资源和窗口外动作是数据口径信息，不单独等同于项目不健康。",
        ]
    )
    _write_text(directory / "data_quality.md", "\n".join(quality_lines))

    annotation = evaluation.get("annotation_2025", {})
    coverage = annotation.get("coverage", {})
    models = annotation.get("models", {})
    model_lines = [
        "# 2025 年人工参考标签下的模型评估",
        "",
        "|指标|baseline-v1|calibrated-v1|",
        "|---|---:|---:|",
        f"|样本数|{models.get('baseline-v1', {}).get('sample_count')}|{models.get('calibrated-v1', {}).get('sample_count')}|",
        f"|accuracy|{models.get('baseline-v1', {}).get('accuracy')}|{models.get('calibrated-v1', {}).get('accuracy')}|",
        f"|macro-F1|{models.get('baseline-v1', {}).get('macro_f1')}|{models.get('calibrated-v1', {}).get('macro_f1')}|",
        "",
        f"- 标注记录数：{coverage.get('annotation_count')}",
        f"- 共识覆盖率：{coverage.get('consensus_coverage')}",
        f"- 冲突样本数：{coverage.get('conflicting_sample_count')}",
        f"- 多标注样本数：{coverage.get('multi_annotated_sample_count')}",
        f"- 原始完全一致率：{coverage.get('raw_agreement_rate')}",
        "- 2024 年没有人工标签，因此不生成 2024 年 accuracy、F1 或混淆矩阵。",
        "- 以上结果保持 provisional=true，只用于当前候选模型比较。",
    ]
    _write_text(directory / "model_evaluation.md", "\n".join(model_lines))


def _write_figures(directory: Path, source: dict[str, Any]) -> None:
    _write_text(
        directory / "annual_scores.svg",
        _bar_svg(
            "Annual model scores",
            ["2024", "2025"],
            {
                "baseline-v1": [
                    source["evaluation"]["annual_models"][year]["baseline-v1"][
                        "average_score"
                    ]
                    for year in ("2024", "2025")
                ],
                "calibrated-v1": [
                    source["evaluation"]["annual_models"][year]["calibrated-v1"][
                        "average_score"
                    ]
                    for year in ("2024", "2025")
                ],
            },
            100,
            "年度平均健康度分数（0-100）",
        ),
    )
    _write_text(
        directory / "monthly_baseline_scores.svg",
        _line_svg(
            "Monthly baseline-v1 scores",
            _monthly_series(source["monthly"], "baseline_score"),
            100,
            "月度 baseline-v1 分数（0-100）",
        ),
    )
    totals: dict[str, dict[str, float]] = defaultdict(
        lambda: defaultdict(float)
    )
    for row in source["monthly"]:
        year = str(row["year"])
        for field in (
            "commit_count",
            "issue_opened_count",
            "pr_opened_count",
            "release_count",
        ):
            totals[year][field] += float(row[field] or 0)
    _write_text(
        directory / "annual_activity_counts.svg",
        _bar_svg(
            "Annual activity counts",
            ["2024", "2025"],
            {
                "Commit": [totals[year]["commit_count"] for year in ("2024", "2025")],
                "Issue": [totals[year]["issue_opened_count"] for year in ("2024", "2025")],
                "Pull Request": [totals[year]["pr_opened_count"] for year in ("2024", "2025")],
                "Release": [totals[year]["release_count"] for year in ("2024", "2025")],
            },
            max(1, max(value for row in totals.values() for value in row.values())),
            "年度事件数量（5 个仓库汇总）",
        ),
    )
    evaluation = source["evaluation"]["annotation_2025"]["models"]
    _write_text(
        directory / "annotation_model_metrics.svg",
        _bar_svg(
            "2025 annotation model metrics",
            ["accuracy", "macro-F1"],
            {
                "baseline-v1": [
                    evaluation["baseline-v1"]["accuracy"],
                    evaluation["baseline-v1"]["macro_f1"],
                ],
                "calibrated-v1": [
                    evaluation["calibrated-v1"]["accuracy"],
                    evaluation["calibrated-v1"]["macro_f1"],
                ],
            },
            1,
            "2025 人工参考标签下的模型指标（0-1）",
        ),
    )


def _monthly_series(
    rows: list[dict[str, str]], field: str
) -> dict[str, list[float | None]]:
    periods = sorted({row["period"] for row in rows})
    by_repo = {
        repo: {row["period"]: _float(row.get(field)) for row in rows if row["repo"] == repo}
        for repo in sorted({row["repo"] for row in rows})
    }
    return {
        repo: [values.get(period) for period in periods]
        for repo, values in by_repo.items()
    }


def _bar_svg(
    title: str,
    categories: list[str],
    series: dict[str, list[float]],
    maximum: float,
    y_label: str,
) -> str:
    width, height = 1000, 560
    left, top, right, bottom = 86, 70, 34, 82
    plot_width, plot_height = width - left - right, height - top - bottom
    colors = ("#0078d4", "#8764b8", "#107c10", "#d83b01")
    group_width = plot_width / max(1, len(categories))
    bar_width = group_width / max(1.0, len(series) + 1)
    parts = [_svg_start(width, height, title)]
    parts.append(_svg_text(24, 34, title, 22, "700", "#1b1a19"))
    parts.append(_svg_text(18, top + plot_height / 2, y_label, 13, "400", "#605e5c", rotate=-90))
    for tick in range(6):
        value = maximum * tick / 5
        y = top + plot_height - plot_height * tick / 5
        parts.append(_line(left, y, width - right, y, "#e1dfdd", 1))
        parts.append(_svg_text(left - 10, y + 4, _format_number(value), 11, "400", "#605e5c", anchor="end"))
    for index, category in enumerate(categories):
        center = left + group_width * (index + 0.5)
        parts.append(_svg_text(center, height - 48, category, 12, "400", "#323130", anchor="middle"))
        for series_index, (name, values) in enumerate(series.items()):
            value = max(0.0, min(maximum, float(values[index])))
            bar_height = plot_height * value / maximum if maximum else 0
            x = center - len(series) * bar_width / 2 + series_index * bar_width
            y = top + plot_height - bar_height
            parts.append(
                f'<rect x="{x:.2f}" y="{y:.2f}" width="{bar_width - 2:.2f}" height="{bar_height:.2f}" fill="{colors[series_index % len(colors)]}"/>'
            )
    legend_x = left
    for index, name in enumerate(series):
        x = legend_x + index * 190
        parts.append(f'<rect x="{x}" y="45" width="12" height="12" fill="{colors[index % len(colors)]}"/>')
        parts.append(_svg_text(x + 18, 55, name, 12, "400", "#323130"))
    parts.append("</svg>")
    return "".join(parts)


def _line_svg(
    title: str,
    series: dict[str, list[float | None]],
    maximum: float,
    y_label: str,
) -> str:
    width, height = 1200, 620
    left, top, right, bottom = 72, 70, 38, 90
    plot_width, plot_height = width - left - right, height - top - bottom
    count = max((len(values) for values in series.values()), default=1)
    colors = ("#0078d4", "#8764b8", "#107c10", "#d83b01", "#5c2d91")
    parts = [_svg_start(width, height, title)]
    parts.append(_svg_text(24, 34, title, 22, "700", "#1b1a19"))
    for tick in range(6):
        value = maximum * tick / 5
        y = top + plot_height - plot_height * tick / 5
        parts.append(_line(left, y, width - right, y, "#e1dfdd", 1))
        parts.append(_svg_text(left - 10, y + 4, _format_number(value), 11, "400", "#605e5c", anchor="end"))
    parts.append(_svg_text(20, top + plot_height / 2, y_label, 13, "400", "#605e5c", rotate=-90))
    for index, period in enumerate(_period_labels(count)):
        x = left + plot_width * index / max(1, count - 1)
        if index % 3 == 0 or index == count - 1:
            parts.append(_svg_text(x, height - 48, period, 10, "400", "#605e5c", anchor="middle"))
    for series_index, (name, values) in enumerate(series.items()):
        color = colors[series_index % len(colors)]
        segments: list[str] = []
        current: list[tuple[float, float]] = []
        for index, value in enumerate(values):
            if value is None:
                if current:
                    segments.append(_polyline(current, color))
                    current = []
                continue
            x = left + plot_width * index / max(1, count - 1)
            y = top + plot_height - plot_height * max(0.0, min(maximum, value)) / maximum
            current.append((x, y))
        if current:
            segments.append(_polyline(current, color))
        parts.extend(segments)
        legend_x = left + series_index * 205
        parts.append(_line(legend_x, 50, legend_x + 14, 50, color, 3))
        parts.append(_svg_text(legend_x + 20, 55, name, 11, "400", "#323130"))
    parts.append("</svg>")
    return "".join(parts)


def _period_labels(count: int) -> list[str]:
    labels = []
    for index in range(count):
        year = 2024 + index // 12
        month = index % 12 + 1
        labels.append(f"{year}-{month:02d}")
    return labels


def _svg_start(width: int, height: int, title: str) -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="img" aria-label="{html.escape(title)}">'
    )


def _svg_text(
    x: float,
    y: float,
    text: str,
    size: int,
    weight: str,
    color: str,
    anchor: str = "start",
    rotate: int | None = None,
) -> str:
    transform = f' transform="rotate({rotate} {x:.2f} {y:.2f})"' if rotate else ""
    return (
        f'<text x="{x:.2f}" y="{y:.2f}" fill="{color}" font-family="Arial, Microsoft YaHei, sans-serif" '
        f'font-size="{size}" font-weight="{weight}" text-anchor="{anchor}"{transform}>{html.escape(str(text))}</text>'
    )


def _line(x1: float, y1: float, x2: float, y2: float, color: str, width: int) -> str:
    return f'<line x1="{x1:.2f}" y1="{y1:.2f}" x2="{x2:.2f}" y2="{y2:.2f}" stroke="{color}" stroke-width="{width}"/>'


def _polyline(points: list[tuple[float, float]], color: str) -> str:
    encoded = " ".join(f"{x:.2f},{y:.2f}" for x, y in points)
    return f'<polyline points="{encoded}" fill="none" stroke="{color}" stroke-width="2.5"/>'


def _float(value: str | None) -> float | None:
    if value in (None, ""):
        return None
    try:
        parsed = float(value)
    except ValueError as exc:
        raise ThesisArtifactsError("source table contains invalid numeric data") from exc
    return parsed if math.isfinite(parsed) else None


def _format_number(value: float) -> str:
    return f"{value:.1f}".rstrip("0").rstrip(".")


def _sha256(path: Path) -> str:
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError as exc:
        raise ThesisArtifactsError("unable to hash source artifact") from exc


def _now() -> str:
    return (
        datetime.now(timezone.utc)
        .replace(microsecond=0)
        .isoformat()
        .replace("+00:00", "Z")
    )


def _write_text(path: Path, value: str) -> None:
    path.write_text(value + "\n", encoding="utf-8")


def _write_json(path: Path, value: dict[str, Any]) -> None:
    path.write_text(
        json.dumps(value, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
