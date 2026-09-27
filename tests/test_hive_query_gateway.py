from __future__ import annotations

import re
from pathlib import Path

from project_health.bigdata.hive_warehouse import METRIC_FIELDS


ROOT = Path(__file__).resolve().parents[1]
JAVA_SOURCE = (ROOT / "docker/hive/query-gateway/HiveQueryGateway.java").read_text(encoding="utf-8")
COMPOSE = (ROOT / "docker-compose.hive-query.yml").read_text(encoding="utf-8")
BASE_COMPOSE = (ROOT / "docker-compose.hive.yml").read_text(encoding="utf-8")
START_SCRIPT = (ROOT / "scripts/start_hive_query.ps1").read_text(encoding="utf-8")
STOP_SCRIPT = (ROOT / "scripts/stop_hive_query.ps1").read_text(encoding="utf-8")


def test_gateway_exposes_only_fixed_read_only_monthly_query() -> None:
    contexts = re.findall(r'createContext\("([^"]+)"', JAVA_SOURCE)
    assert contexts == ["/health", "/monthly-metrics"]
    assert "executeQuery()" in JAVA_SOURCE
    assert "prepareStatement(MONTHLY_METRICS_SQL)" in JAVA_SOURCE
    assert "setQueryTimeout(6)" in JAVA_SOURCE
    assert "executeUpdate" not in JAVA_SOURCE
    assert "createStatement" not in JAVA_SOURCE
    assert "jdbc:hive2://hiveserver2:10000/project_health_v2" in JAVA_SOURCE

    sql = re.search(r'MONTHLY_METRICS_SQL\s*=\s*(.*?);', JAVA_SOURCE, re.DOTALL)
    assert sql is not None
    projection = re.findall(r'"([^"]*)"', sql.group(1))
    statement = "".join(projection)
    expected_fields = ["repo", "source_run_id", "period", "period_start", "period_end", *METRIC_FIELDS]
    selected_fields = re.search(r"SELECT\s+(.*?)\s+FROM", statement)
    assert selected_fields is not None
    assert [field.strip() for field in selected_fields.group(1).split(",")] == expected_fields
    assert statement.count("?") == 5
    assert "attempt_id = ? AND experiment_id = ? AND repo = ?" in statement
    assert "period >= ? AND period <= ?" in statement


def test_gateway_accepts_exactly_the_single_repository_filter_contract() -> None:
    parameter_block = re.search(r"QUERY_PARAMETERS\s*=\s*new HashSet<>\(Arrays.asList\((.*?)\)\)", JAVA_SOURCE, re.DOTALL)
    assert parameter_block is not None
    parameters = re.findall(r'"([a-z_]+)"', parameter_block.group(1))
    assert parameters == ["attempt_id", "experiment_id", "repo", "start_period", "end_period"]
    assert "values.keySet().equals(QUERY_PARAMETERS)" in JAVA_SOURCE
    assert "values.putIfAbsent(name, value) != null" in JAVA_SOURCE
    assert "REPOSITORY.matcher(repo).matches()" in JAVA_SOURCE
    assert "start.isAfter(end)" in JAVA_SOURCE

    row_block = re.search(r"ROW_FIELDS\s*=\s*\{(.*?)\};", JAVA_SOURCE, re.DOTALL)
    assert row_block is not None
    row_fields = re.findall(r'"([a-z_]+)"', row_block.group(1))
    assert row_fields == ["repo", "source_run_id", "period", "period_start", "period_end", *METRIC_FIELDS]


def test_compose_isolates_gateway_on_loopback_and_existing_network() -> None:
    assert "image: apache/hive:4.2.1" in COMPOSE
    assert 'published: "18765"' in COMPOSE
    assert 'host_ip: "127.0.0.1"' in COMPOSE
    assert "name: project-health-plan33-hive_hive_isolated" in COMPOSE
    gateway_service = re.search(
        r"(?ms)^  hive-query-gateway:\n(.*?)(?=^networks:)", COMPOSE
    )
    assert gateway_service is not None
    assert re.search(
        r"(?ms)^    networks:\n      - hive_isolated\n      - gateway_host\s*$",
        gateway_service.group(1),
    )
    assert re.search(
        r"(?ms)^  gateway_host:\n    name: project-health-plan33-hive_gateway_host\n"
        r"    driver: bridge\n    internal: false\s*$",
        COMPOSE,
    )
    assert "gateway_host" not in BASE_COMPOSE
    assert "hive_isolated:\n    internal: true" in BASE_COMPOSE
    assert "source: ./docker/hive/query-gateway" in COMPOSE
    assert "read_only: true" in COMPOSE
    assert "condition: service_healthy" in COMPOSE
    assert "healthcheck:" in COMPOSE
    assert "Refusing to start without formatting." in COMPOSE or "refusing to start without formatting." in COMPOSE.lower()
    assert "build:" not in COMPOSE
    assert "pull_policy:" not in COMPOSE
    assert "type: volume" not in COMPOSE
    assert "project-health-plan33-hive-namenode-data" in COMPOSE
    assert "external: true" in COMPOSE
    assert "hive-query-gateway:" in COMPOSE


def test_service_scripts_reuse_existing_stack_without_mutating_volumes() -> None:
    assert "project-health-plan33-hive-namenode-data" in START_SCRIPT
    assert "/data/dfs/name/current/VERSION" in START_SCRIPT
    assert "'--pull=never'" in START_SCRIPT
    assert "'up', '--detach', '--pull', 'never', '--wait'" in START_SCRIPT
    assert "'volume', 'inspect'" in START_SCRIPT
    assert "'network', 'inspect'" in START_SCRIPT
    assert "docker-compose.hive-query.yml" in START_SCRIPT
    assert "'stop'" in STOP_SCRIPT
    assert "'down'" not in START_SCRIPT.lower()

    for script in (START_SCRIPT, STOP_SCRIPT):
        lowered = script.lower()
        assert "down -v" not in lowered
        assert "system prune" not in lowered
        assert "volume rm" not in lowered
        assert "namenode -format" not in lowered
