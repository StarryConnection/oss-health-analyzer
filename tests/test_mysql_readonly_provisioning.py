from __future__ import annotations

import json
import os
import re
import secrets
import shutil
import subprocess
import textwrap
from pathlib import Path

import pytest


PROJECT_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = PROJECT_ROOT / "scripts" / "provision_mysql_readonly.ps1"
COMPOSE_FILE = PROJECT_ROOT / "docker-compose.mysql.yml"
ALLOWED_TABLES = {
    "curated_runs",
    "curated_metrics",
    "curated_health",
    "aggregate_reports",
}

FAKE_DOCKER = r"""
import json
import os
import sys

args = sys.argv[1:]
sql = sys.stdin.buffer.read().decode("utf-8", errors="replace")
with open(os.environ["FAKE_DOCKER_RECORD"], "a", encoding="utf-8") as record:
    record.write(json.dumps({"args": args, "sql": sql}) + "\n")

scenario = os.environ.get("FAKE_DOCKER_SCENARIO", "success")
def emit(value):
    sys.stdout.write(value + "\n")

if args[:2] == ["context", "show"]:
    emit("fake-local")
elif args[:2] == ["context", "inspect"]:
    if scenario == "remote_context":
        endpoint = "ssh://example.invalid"
    elif scenario == "unix_context":
        endpoint = "unix:///var/run/docker.sock"
    elif scenario == "remote_pipe_context":
        endpoint = "npipe:////server/pipe/docker_engine"
    else:
        endpoint = "npipe:////./pipe/docker_engine"
    emit(endpoint)
elif args and "compose" in args and "ps" in args:
    health = "starting" if scenario == "unhealthy" else "healthy"
    container = {"ID": "fake-container", "Service": "mysql", "State": "running", "Health": health}
    if scenario == "ps_array":
        emit(json.dumps([container]))
    elif scenario == "multiple_containers":
        emit(json.dumps([container, {**container, "ID": "second-container"}]))
    elif scenario == "invalid_ps":
        emit("not-json")
    else:
        emit(json.dumps(container))
elif args and "compose" in args and "port" in args:
    if scenario == "multiple_ports":
        emit("127.0.0.1:3307")
        emit("0.0.0.0:3307")
    else:
        emit("0.0.0.0:3307" if scenario == "non_loopback" else "127.0.0.1:3307")
elif args and "compose" in args and "exec" in args:
    if "READONLY_ROLE_PREFLIGHT_OK" in sql:
        if scenario == "preflight_role":
            emit("READONLY_ROLE_EDGE:existing_role@localhost")
        else:
            emit("READONLY_LOG_RAW:1" if scenario == "log_raw_on" else "READONLY_LOG_RAW:0")
            emit(
                "READONLY_MANDATORY_ROLES:mandatory_role@%"
                if scenario == "mandatory_roles"
                else "READONLY_MANDATORY_ROLES:"
            )
            emit("READONLY_ROLE_PREFLIGHT_OK")
    elif "READONLY_GRANTS_BEGIN" in sql:
        if scenario == "exec_error":
            sys.stderr.write("fake mysql diagnostic\n")
            sys.exit(7)
        user = os.environ["FAKE_API_USER"]
        database = os.environ["FAKE_DATABASE"]
        grants = [f"GRANT USAGE ON *.* TO `{user}`@`%`"]
        grants.extend(
            f"GRANT SELECT ON `{database}`.`{table}` TO `{user}`@`%`"
            for table in ("curated_runs", "curated_metrics", "curated_health", "aggregate_reports")
        )
        if scenario == "extra_grant":
            grants.append(f"GRANT UPDATE ON `{database}`.* TO `{user}`@`%`")
        emit("READONLY_GRANTS_BEGIN")
        for grant in grants:
            emit(grant)
        if scenario == "after_role":
            emit("READONLY_ROLE_EDGE:unexpected_role@localhost")
        if scenario != "missing_marker":
            emit("READONLY_GRANTS_END")
    else:
        sys.stderr.write("unexpected SQL input\n")
        sys.exit(8)
else:
    sys.stderr.write("unexpected fake docker command\n")
    sys.exit(9)
"""


def _script() -> str:
    return SCRIPT.read_text(encoding="utf-8")


def _powershell() -> str:
    executable = shutil.which("pwsh") or shutil.which("powershell")
    if executable is None:
        pytest.skip("PowerShell is unavailable")
    return executable


def _env_text(*, api_user: str = "api_reader", password_value: str | None = None) -> str:
    if password_value is None:
        password_value = "'" + secrets.token_urlsafe(12) + "$'"
    return "\n".join(
        (
            "MYSQL_DATABASE=sample_db",
            "MYSQL_USER=writer",
            f"MYSQL_API_USER={api_user}",
            f"MYSQL_API_PASSWORD={password_value}",
            "",
        )
    )


def _escape_mysql(password: str) -> str:
    escapes = {
        "\0": r"\0",
        "\b": r"\b",
        "\t": r"\t",
        "\n": r"\n",
        "\r": r"\r",
        "\x1a": r"\Z",
        '"': r'\"',
        "'": r"\'",
        "\\": r"\\",
    }
    return "".join(escapes.get(character, character) for character in password)


def _run_script(
    tmp_path: Path,
    *,
    env_text: str | None = None,
    create_env_file: bool = True,
    process_env: dict[str, str] | None = None,
    scenario: str = "success",
    docker_host: str = "npipe:////./pipe/docker_engine",
    docker_context: str = "",
    secret: str | None = None,
) -> tuple[subprocess.CompletedProcess[str], dict[str, object], list[dict[str, object]], str]:
    repo = tmp_path / "repo-copy"
    (repo / "scripts").mkdir(parents=True)
    shutil.copy2(SCRIPT, repo / "scripts" / SCRIPT.name)
    shutil.copy2(COMPOSE_FILE, repo / "docker-compose.mysql.yml")
    if create_env_file:
        (repo / ".env").write_text(env_text or _env_text(), encoding="utf-8")

    fake_bin = tmp_path / "fake-bin"
    fake_bin.mkdir()
    fake_script = fake_bin / "fake_docker.py"
    fake_script.write_text(textwrap.dedent(FAKE_DOCKER), encoding="utf-8")
    (fake_bin / "docker.cmd").write_text(
        '@echo off\r\npython "%FAKE_DOCKER_SCRIPT%" %*\r\nexit /b %ERRORLEVEL%\r\n',
        encoding="ascii",
    )
    record_path = tmp_path / "docker-record.jsonl"
    test_env = os.environ.copy()
    test_env["PATH"] = str(fake_bin) + os.pathsep + test_env.get("PATH", "")
    test_env["FAKE_DOCKER_SCRIPT"] = str(fake_script)
    test_env["FAKE_DOCKER_RECORD"] = str(record_path)
    test_env["FAKE_DOCKER_SCENARIO"] = scenario
    for key in ("MYSQL_DATABASE", "MYSQL_USER", "MYSQL_API_USER", "MYSQL_API_PASSWORD"):
        test_env.pop(key, None)
    test_env.update(process_env or {})
    test_env["FAKE_API_USER"] = (process_env or {}).get("MYSQL_API_USER", "api_reader")
    test_env["FAKE_DATABASE"] = (process_env or {}).get("MYSQL_DATABASE", "sample_db")
    test_env["DOCKER_HOST"] = docker_host
    test_env["DOCKER_CONTEXT"] = docker_context
    result = subprocess.run(
        [_powershell(), "-NoLogo", "-NoProfile", "-NonInteractive", "-File", str(repo / "scripts" / SCRIPT.name)],
        cwd=repo,
        env=test_env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=30,
        check=False,
    )
    if secret is not None and (secret in result.stdout or secret in result.stderr):
        pytest.fail("Provisioning output exposed the test secret")
    try:
        summary = json.loads(result.stdout.strip())
    except json.JSONDecodeError:
        pytest.fail("Provisioning did not return one JSON summary")
    records = []
    if record_path.exists():
        records = [json.loads(line) for line in record_path.read_text(encoding="utf-8").splitlines()]
    return result, summary, records, record_path.read_text(encoding="utf-8") if record_path.exists() else ""


def test_complete_process_environment_succeeds_without_dotenv(tmp_path: Path) -> None:
    secret = secrets.token_urlsafe(12) + "'process"
    process_env = {
        "MYSQL_DATABASE": "process_db",
        "MYSQL_USER": "process_writer",
        "MYSQL_API_USER": "process_reader",
        "MYSQL_API_PASSWORD": secret,
    }
    result, summary, records, _ = _run_script(
        tmp_path,
        create_env_file=False,
        process_env=process_env,
        secret=secret,
    )
    assert result.returncode == 0
    assert summary["status"] == "success"
    assert _compose_operations(records) == ["ps", "port", "exec", "exec"]
    mutation_sql = next(str(record["sql"]) for record in records if "READONLY_GRANTS_BEGIN" in str(record["sql"]))
    assert "GRANT SELECT ON `process_db`.`curated_runs` TO 'process_reader'@'%';" in mutation_sql
    assert f"IDENTIFIED BY '{_escape_mysql(secret)}'" in mutation_sql
    assert not (tmp_path / "repo-copy" / ".env").exists()


def test_process_environment_overrides_dotenv_without_rewriting_it(tmp_path: Path) -> None:
    secret = secrets.token_urlsafe(12) + "'process"
    dotenv = _env_text(api_user="dotenv_reader", password_value="'dotenv-password'").replace(
        "MYSQL_USER=writer", "MYSQL_USER=process_reader"
    )
    process_env = {
        "MYSQL_USER": "process_writer",
        "MYSQL_API_USER": "process_reader",
        "MYSQL_API_PASSWORD": secret,
    }
    result, summary, records, _ = _run_script(
        tmp_path,
        env_text=dotenv,
        process_env=process_env,
        secret=secret,
    )
    assert result.returncode == 0
    assert summary["status"] == "success"
    mutation_sql = next(
        str(record["sql"])
        for record in records
        if "READONLY_GRANTS_BEGIN" in str(record["sql"])
    )
    assert "GRANT SELECT ON `sample_db`.`curated_runs` TO 'process_reader'@'%';" in mutation_sql
    assert f"IDENTIFIED BY '{_escape_mysql(secret)}'" in mutation_sql
    assert "dotenv_reader" not in mutation_sql
    assert "dotenv-password" not in mutation_sql
    assert (tmp_path / "repo-copy" / ".env").read_text(encoding="utf-8") == dotenv


def test_missing_process_credential_without_dotenv_fails_before_docker(tmp_path: Path) -> None:
    process_env = {
        "MYSQL_DATABASE": "process_db",
        "MYSQL_USER": "process_writer",
        "MYSQL_API_USER": "process_reader",
    }
    result, summary, records, _ = _run_script(
        tmp_path,
        create_env_file=False,
        process_env=process_env,
    )
    assert result.returncode == 1
    assert summary == {"status": "failed", "error": "mysql read-only provisioning failed"}
    assert records == []


def _compose_operations(records: list[dict[str, object]]) -> list[str]:
    operations = []
    for record in records:
        args = record["args"]
        if isinstance(args, list) and "compose" in args:
            operations.extend(operation for operation in ("ps", "port", "exec") if operation in args)
    return operations


def test_script_grants_only_the_four_api_tables() -> None:
    source = _script()
    table_list = re.search(r"\$apiTables\s*=\s*@\((.*?)\)", source, re.DOTALL)
    assert table_list is not None
    tables = re.findall(r"'([a-z0-9_]+)'", table_list.group(1))
    assert len(tables) == 4
    assert set(tables) == ALLOWED_TABLES
    assert '"GRANT SELECT ON ``$databaseName``.``$table`` TO $account;"' in source
    assert "REVOKE ALL PRIVILEGES, GRANT OPTION FROM $account" in source
    assert "SET DEFAULT ROLE NONE TO $account" in source
    assert "SHOW GRANTS FOR $account" in source
    assert source.count("FROM mysql.role_edges") == 2
    assert source.count("FROM mysql.default_roles") == 2
    assert "DROP USER" not in source.upper()
    assert "schema_migrations" not in source.lower()
    assert "GRANT SELECT ON $databaseName.*" not in source


def test_script_limits_compose_actions_and_checks_local_docker_endpoint() -> None:
    source = _script()
    calls = re.findall(r"Invoke-Compose\s+-Arguments\s+@\((.*?)\)", source, re.DOTALL)
    assert len(calls) == 4
    assert [re.search(r"'([^']+)'", call).group(1) for call in calls] == ["ps", "port", "exec", "exec"]
    assert "DOCKER_HOST" in source and "DOCKER_CONTEXT" in source
    assert "context', 'show" in source and "context', 'inspect" in source
    assert "$script:dockerEndpointArguments" in source
    assert "@@GLOBAL.log_raw" in source
    assert "@@GLOBAL.mandatory_roles" in source
    assert "npipe:////\\./pipe/" in source
    assert "single-admin maintenance window" in source
    assert "unix://.+" in source
    assert "npipe:////\\./pipe/[^/\\\\]+" in source
    assert "127\\.0\\.0\\.1" in source
    assert "2>$null" in source
    assert re.search(r"docker\s+compose\s+(?:up|start|down|rm|stop)\b", source, re.IGNORECASE) is None


def test_credentials_use_escaped_sql_literals_only_in_identified_by() -> None:
    source = _script()
    assert "passwordHex" not in source
    assert "0x$password" not in source
    assert "QUOTE(@api_password)" not in source
    assert "ConvertTo-MySqlStringContent" in source
    assert "NO_BACKSLASH_ESCAPES" in source
    assert source.count("IDENTIFIED BY '$escapedPassword'") == 2
    assert "MYSQL_PWD=\"$MYSQL_ROOT_PASSWORD\"" in source
    assert "-InputText $sql" in source
    assert "-InputText $rolePreflightSql" in source
    assert "2>$null" in source


def test_env_interpolation_is_rejected_except_for_single_quoted_literals() -> None:
    source = _script()
    assert "[string]::IsNullOrEmpty($apiUser)" in source
    assert "$apiUser -ieq 'root'" in source
    assert "$apiUser -ieq $writeUser" in source
    assert "\\A[A-Za-z0-9_]{1,64}\\z" in source
    assert "\\A[A-Za-z0-9_]{1,32}\\z" in source
    assert "$value.Contains('$')" in source
    assert "$quote -eq [char]34 -and $body.Contains('$')" in source


def test_powershell_abstract_syntax_tree_parses_when_available() -> None:
    path_literal = "'" + str(SCRIPT).replace("'", "''") + "'"
    command = (
        "$tokens = $null; $parseErrors = $null; "
        f"[void][System.Management.Automation.Language.Parser]::ParseFile({path_literal}, "
        "[ref]$tokens, [ref]$parseErrors); "
        "if ($parseErrors.Count -gt 0) { exit 1 }"
    )
    result = subprocess.run(
        [_powershell(), "-NoLogo", "-NoProfile", "-NonInteractive", "-Command", command],
        capture_output=True,
        text=True,
        timeout=20,
        check=False,
    )
    assert result.returncode == 0, "PowerShell AST parsing failed"


def test_invalid_account_fails_before_docker(tmp_path: Path) -> None:
    result, summary, records, _ = _run_script(
        tmp_path,
        env_text=_env_text(api_user="root"),
    )
    assert result.returncode == 1
    assert summary["status"] == "failed"
    assert records == []


@pytest.mark.parametrize("quote_mode", ["unquoted", "double"])
def test_unquoted_and_double_quoted_env_interpolation_fails_closed(
    tmp_path: Path, quote_mode: str
) -> None:
    interpolation = "probe$" + secrets.token_urlsafe(8)
    password_value = interpolation if quote_mode == "unquoted" else f'"{interpolation}"'
    result, summary, records, _ = _run_script(
        tmp_path,
        env_text=_env_text(password_value=password_value),
    )
    assert result.returncode == 1
    assert summary["status"] == "failed"
    assert records == []


@pytest.mark.parametrize(
    ("scenario", "expected_operations"),
    [
        ("unhealthy", ["ps"]),
        ("non_loopback", ["ps", "port"]),
        ("multiple_ports", ["ps", "port"]),
    ],
)
def test_unhealthy_service_and_non_loopback_port_bindings_fail_before_sql(
    tmp_path: Path, scenario: str, expected_operations: list[str]
) -> None:
    result, summary, records, _ = _run_script(tmp_path, scenario=scenario)
    assert result.returncode == 1
    assert summary["status"] == "failed"
    assert _compose_operations(records) == expected_operations
    assert all(not record["sql"] for record in records)


@pytest.mark.parametrize("scenario", ["multiple_containers", "invalid_ps"])
def test_invalid_or_multiple_mysql_containers_fail_before_sql(tmp_path: Path, scenario: str) -> None:
    result, summary, records, _ = _run_script(tmp_path, scenario=scenario)
    assert result.returncode == 1
    assert summary["status"] == "failed"
    assert _compose_operations(records) == ["ps"]
    assert all(not record["sql"] for record in records)


def test_ps_json_array_with_one_container_succeeds(tmp_path: Path) -> None:
    result, summary, records, _ = _run_script(tmp_path, scenario="ps_array")
    assert result.returncode == 0
    assert summary["status"] == "success"
    assert _compose_operations(records) == ["ps", "port", "exec", "exec"]


@pytest.mark.parametrize(
    ("docker_host", "docker_context", "scenario", "expected_records"),
    [
        ("tcp://docker.example.invalid:2376", "", "success", 0),
        ("npipe:////server/pipe/docker_engine", "", "success", 0),
        ("", "remote", "remote_context", 1),
        ("", "remote-pipe", "remote_pipe_context", 1),
    ],
)
def test_remote_docker_endpoint_is_rejected(
    tmp_path: Path, docker_host: str, docker_context: str, scenario: str, expected_records: int
) -> None:
    result, summary, records, _ = _run_script(
        tmp_path,
        scenario=scenario,
        docker_host=docker_host,
        docker_context=docker_context,
    )
    assert result.returncode == 1
    assert summary["status"] == "failed"
    assert len(records) == expected_records
    assert _compose_operations(records) == []


def test_existing_role_fails_before_mutation(tmp_path: Path) -> None:
    result, summary, records, _ = _run_script(tmp_path, scenario="preflight_role")
    assert result.returncode == 1
    assert summary["status"] == "failed"
    assert _compose_operations(records) == ["ps", "port", "exec"]
    sql_inputs = [record["sql"] for record in records if record["sql"]]
    assert len(sql_inputs) == 1
    assert "READONLY_ROLE_PREFLIGHT_OK" in sql_inputs[0]
    assert "CREATE USER" not in sql_inputs[0]
    assert "GRANT SELECT" not in sql_inputs[0]


def test_log_raw_on_fails_before_mutation(tmp_path: Path) -> None:
    result, summary, records, _ = _run_script(tmp_path, scenario="log_raw_on")
    assert result.returncode == 1
    assert summary["status"] == "failed"
    assert _compose_operations(records) == ["ps", "port", "exec"]
    preflight_sql = str(records[-1]["sql"])
    assert "@@GLOBAL.log_raw" in preflight_sql
    assert "CREATE USER" not in preflight_sql
    assert "GRANT SELECT" not in preflight_sql


def test_mandatory_roles_fail_before_mutation(tmp_path: Path) -> None:
    result, summary, records, _ = _run_script(tmp_path, scenario="mandatory_roles")
    assert result.returncode == 1
    assert summary["status"] == "failed"
    assert _compose_operations(records) == ["ps", "port", "exec"]
    preflight_sql = str(records[-1]["sql"])
    assert "@@GLOBAL.mandatory_roles" in preflight_sql
    assert "CREATE USER" not in preflight_sql
    assert "GRANT SELECT" not in preflight_sql


@pytest.mark.parametrize(
    "password_case",
    ["randomized", "fixed_contains_0x"],
    ids=["randomized", "fixed-hex-like-password"],
)
@pytest.mark.parametrize(
    ("docker_host", "docker_context", "scenario", "expected_endpoint_args"),
    [
        ("npipe:////./pipe/docker_engine", "", "success", ["--host", "npipe:////./pipe/docker_engine"]),
        ("", "fake-local", "unix_context", ["--context", "fake-local"]),
    ],
)
def test_single_quoted_dollar_password_succeeds_with_exact_grants_and_pinned_endpoint(
    tmp_path: Path,
    docker_host: str,
    docker_context: str,
    scenario: str,
    expected_endpoint_args: list[str],
    password_case: str,
) -> None:
    secret = (
        secrets.token_urlsafe(12) + r"\tail$quote'bad;#"
        if password_case == "randomized"
        else r"fixed-0xA19f$quote'\tail;#"
    )
    dotenv_password = "'" + secret.replace("'", "\\'") + "'"
    result, summary, records, record_text = _run_script(
        tmp_path,
        env_text=_env_text(password_value=dotenv_password),
        scenario=scenario,
        docker_host=docker_host,
        docker_context=docker_context,
        secret=secret,
    )
    assert result.returncode == 0
    assert summary == {
        "status": "success",
        "service": "mysql",
        "privileges": "table_select",
        "tables": ["curated_runs", "curated_metrics", "curated_health", "aggregate_reports"],
    }
    assert _compose_operations(records) == ["ps", "port", "exec", "exec"]
    for record in records:
        args = record["args"]
        if isinstance(args, list) and "compose" in args:
            compose_index = args.index("compose")
            if args[compose_index - 2 : compose_index] != expected_endpoint_args:
                pytest.fail("A Compose call did not use the verified Docker endpoint")
    mutation_sql = next(
        str(record["sql"]) for record in records if "READONLY_GRANTS_BEGIN" in str(record["sql"])
    )
    grant_lines = [line.strip() for line in mutation_sql.splitlines() if line.strip().upper().startswith("GRANT ")]
    expected_grants = {
        f"GRANT SELECT ON `sample_db`.`{table}` TO 'api_reader'@'%';"
        for table in ALLOWED_TABLES
    }
    assert len(grant_lines) == 4
    assert set(grant_lines) == expected_grants
    assert all(".*" not in line for line in grant_lines)
    escaped = _escape_mysql(secret)
    identified_by_clause = f"IDENTIFIED BY '{escaped}'"
    if mutation_sql.count(identified_by_clause) != 2:
        pytest.fail("The mutation SQL did not contain both escaped password positions")
    inspected_sql = mutation_sql.replace(
        identified_by_clause,
        "IDENTIFIED BY '<validated password literal>'",
    )
    if mutation_sql.index("SET SESSION sql_mode") > mutation_sql.index("CREATE USER"):
        pytest.fail("sql_mode was not fixed before account statements")
    if re.search(r"\b0x[0-9a-f]+\b", inspected_sql, re.IGNORECASE) or re.search(
        r"\bQUOTE\s*\(", inspected_sql, re.IGNORECASE
    ):
        pytest.fail("The mutation SQL contained reversible hex or dynamic password quoting")
    if secret in result.stdout or secret in result.stderr or secret in record_text:
        pytest.fail("The success output or command record exposed the original password")


@pytest.mark.parametrize("scenario", ["extra_grant", "after_role", "missing_marker", "exec_error"])
def test_unexpected_grants_roles_markers_or_stderr_fail_generically(
    tmp_path: Path, scenario: str
) -> None:
    result, summary, records, _ = _run_script(tmp_path, scenario=scenario)
    assert result.returncode == 1
    assert summary == {"status": "failed", "error": "mysql read-only provisioning failed"}
    assert _compose_operations(records) == ["ps", "port", "exec", "exec"]
    if scenario == "exec_error" and "fake mysql diagnostic" in result.stdout + result.stderr:
        pytest.fail("The script echoed fake MySQL stderr")
