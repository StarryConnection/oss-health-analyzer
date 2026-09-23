[CmdletBinding()]
param(
    [string]$ScenarioId = ""
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$repoRoot = Split-Path -Parent $PSScriptRoot
$composeFile = Join-Path $repoRoot "docker-compose.spark-hdfs.yml"
$composeEnv = Join-Path $repoRoot "docker\spark-hdfs\compose.env"
$reportRoot = Join-Path $repoRoot "data\reports\spark_hdfs"
if (-not $ScenarioId) {
    $ScenarioId = [DateTime]::UtcNow.ToString("yyyyMMdd'T'HHmmssfff'Z'", [Globalization.CultureInfo]::InvariantCulture)
}
if ($ScenarioId -notmatch '^[A-Za-z0-9][A-Za-z0-9._-]*$') {
    throw "ScenarioId is not a safe identifier."
}
$scenarioId = $ScenarioId
$scenarioRoot = Join-Path $reportRoot "scenarios\$scenarioId"
$scenarioManifestPath = Join-Path $scenarioRoot "scenario_manifest.json"
$composePrefix = @("--env-file", $composeEnv, "--file", $composeFile)
$previousPythonPath = [Environment]::GetEnvironmentVariable("PYTHONPATH", "Process")

if (-not (Test-Path -LiteralPath $composeFile -PathType Leaf) -or
    -not (Test-Path -LiteralPath $composeEnv -PathType Leaf)) {
    throw "Spark/HDFS Compose files are missing."
}
if (Test-Path -LiteralPath $scenarioRoot) {
    throw "The unique synthetic scenario directory already exists."
}
$null = & docker info --format "{{.ServerVersion}}" 2>$null
if ($LASTEXITCODE -ne 0) {
    throw "Docker Engine is unavailable. Start Docker Desktop manually, then rerun this script."
}

function Invoke-SparkScenario {
    param(
        [string]$InputUri,
        [string]$ExpectedMetrics,
        [string]$OutputFile
    )
    $output = & docker compose @composePrefix exec -T spark-client `
        /opt/spark/bin/spark-submit --master "local[1]" `
        /workspace/spark_hdfs_parity_entry.py `
        --input-dir $InputUri `
        --expected-metrics $ExpectedMetrics `
        --output-file $OutputFile `
        --master "local[1]" 2>&1
    return [pscustomobject]@{ exit_code = $LASTEXITCODE; output = @($output) }
}

try {
    $env:PYTHONPATH = Join-Path $repoRoot "src"
    & python (Join-Path $PSScriptRoot "create_spark_parity_scenarios.py") `
        --output-dir $scenarioRoot *> $null
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath $scenarioManifestPath -PathType Leaf)) {
        throw "Unable to create synthetic parity scenarios."
    }

    $scenarioManifest = Get-Content -LiteralPath $scenarioManifestPath -Raw | ConvertFrom-Json
    if ($scenarioManifest.schema_version -ne 1 -or @($scenarioManifest.cases.PSObject.Properties).Count -ne 3) {
        throw "Synthetic scenario manifest is invalid."
    }
    $results = @()
    foreach ($name in @("temporal", "sparse")) {
        $case = $scenarioManifest.cases.$name
        $relativeInput = $case.processed_directory.Replace("\", "/")
        $relativeMetrics = $case.metrics_file.Replace("\", "/")
        $inputUri = "file:///workspace/reports/scenarios/$scenarioId/$relativeInput"
        $expectedMetrics = "/workspace/reports/scenarios/$scenarioId/$relativeMetrics"
        $reportRelative = "reports/$name.json"
        $reportPath = Join-Path $scenarioRoot $reportRelative
        $reportInContainer = "/workspace/reports/scenarios/$scenarioId/$($reportRelative.Replace('\', '/'))"
        $null = New-Item -ItemType Directory -Path (Split-Path -Parent $reportPath) -Force
        $execution = Invoke-SparkScenario -InputUri $inputUri -ExpectedMetrics $expectedMetrics -OutputFile $reportInContainer
        if ($execution.exit_code -ne 0 -or -not (Test-Path -LiteralPath $reportPath -PathType Leaf)) {
            throw "Spark rejected the $name synthetic scenario unexpectedly."
        }
        $report = Get-Content -LiteralPath $reportPath -Raw | ConvertFrom-Json
        if ($report.status -ne "success" -or $report.mismatch_count -ne 0 -or
            $report.period_count -ne $case.period_count -or @($report.compared_fields).Count -ne 13) {
            throw "Spark parity failed the $name synthetic scenario."
        }
        if ($name -eq "temporal") {
            $months = @{}; foreach ($period in $report.periods) { $months[$period.period] = $period.spark }
            if ($months["2024-01"].issue_closed_count -ne 1 -or
                $months["2024-02"].issue_closed_count -ne 1 -or
                $months["2024-02"].pr_merged_count -ne 1 -or
                $months["2024-03"].pr_merged_duration_sample_count -ne 0 -or
                $months["2024-04"].pr_closed_count -ne 0 -or
                $months["2024-04"].pr_merged_count -ne 1 -or
                $null -ne $months["2024-04"].pr_merge_rate -or
                $months["2024-04"].active_contributor_count -ne 4) {
                throw "Spark temporal boundary assertions failed."
            }
        }
        else {
            $gap = $report.periods | Where-Object { $_.period -eq "2024-02" } | Select-Object -First 1
            if ($null -eq $gap -or $gap.spark.commit_count -ne 0 -or
                $gap.spark.issue_opened_count -ne 0 -or $null -ne $gap.spark.pr_merge_rate -or
                $null -ne $gap.spark.issue_closed_median_days) {
                throw "Spark empty-month and empty-resource assertions failed."
            }
        }
        $results += [pscustomobject]@{
            name = $name
            status = "success"
            period_count = $report.period_count
            compared_field_count = @($report.compared_fields).Count
            mismatch_count = $report.mismatch_count
            report_file = $reportRelative.Replace("\", "/")
        }
    }

    $bad = $scenarioManifest.cases.malformed
    $badInput = "file:///workspace/reports/scenarios/$scenarioId/$($bad.processed_directory.Replace('\', '/'))"
    $badMetrics = "/workspace/reports/scenarios/$scenarioId/$($bad.metrics_file.Replace('\', '/'))"
    $badReportRelative = "reports/malformed-must-not-exist.json"
    $badReport = Join-Path $scenarioRoot $badReportRelative
    $badReportContainer = "/workspace/reports/scenarios/$scenarioId/$badReportRelative"
    $rejection = Invoke-SparkScenario -InputUri $badInput -ExpectedMetrics $badMetrics -OutputFile $badReportContainer
    if ($rejection.exit_code -eq 0 -or (Test-Path -LiteralPath $badReport)) {
        throw "Spark did not reject the malformed JSON scenario safely."
    }
    $results += [pscustomobject]@{
        name = "malformed"
        status = "rejected_as_expected"
        period_count = 0
        compared_field_count = 13
        mismatch_count = $null
        report_file = $null
    }

    $summary = [ordered]@{
        schema_version = 1
        status = "success"
        scenario_id = $scenarioId
        generated_at = [DateTime]::UtcNow.ToString("yyyy-MM-ddTHH:mm:ssZ", [Globalization.CultureInfo]::InvariantCulture)
        window = $scenarioManifest.window
        compared_fields = @(
            "commit_count", "issue_opened_count", "issue_closed_count", "pr_opened_count",
            "pr_closed_count", "pr_merged_count", "pr_merge_rate", "active_contributor_count",
            "release_count", "issue_closed_duration_sample_count", "issue_closed_median_days",
            "pr_merged_duration_sample_count", "pr_merged_median_days"
        )
        cases = $results
        scope = "Synthetic inputs executed by Spark in the Docker Spark container using local mode."
    }
    $summaryPath = Join-Path $scenarioRoot "summary.json"
    $partialPath = "$summaryPath.partial"
    $summary | ConvertTo-Json -Depth 12 | Set-Content -LiteralPath $partialPath -Encoding utf8
    Move-Item -LiteralPath $partialPath -Destination $summaryPath
    Write-Host "Spark synthetic scenarios passed: $scenarioRoot"
}
finally {
    [Environment]::SetEnvironmentVariable("PYTHONPATH", $previousPythonPath, "Process")
}
