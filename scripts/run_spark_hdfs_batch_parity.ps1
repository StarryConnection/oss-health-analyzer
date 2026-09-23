[CmdletBinding()]
param(
    [string[]]$ExperimentReports = @(
        "data/reports/experiments/health-v1-2024.json",
        "data/reports/experiments/health-v1-2025-final.json"
    )
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$repoRoot = Split-Path -Parent $PSScriptRoot
$composeFile = Join-Path $repoRoot "docker-compose.spark-hdfs.yml"
$composeEnv = Join-Path $repoRoot "docker\spark-hdfs\compose.env"
$reportRoot = Join-Path $repoRoot "data\reports\spark_hdfs"
$pythonPathBefore = [Environment]::GetEnvironmentVariable("PYTHONPATH", "Process")
$batchId = [DateTime]::UtcNow.ToString("yyyyMMdd'T'HHmmssfff'Z'", [Globalization.CultureInfo]::InvariantCulture)
$scenarioId = [DateTime]::UtcNow.AddMilliseconds(1).ToString("yyyyMMdd'T'HHmmssfff'Z'", [Globalization.CultureInfo]::InvariantCulture)
$batchDirectory = Join-Path $reportRoot "batches\$batchId"
$batchManifest = Join-Path $batchDirectory "batch_manifest.json"
$executionFile = Join-Path $batchDirectory "execution.json"
$summaryFile = Join-Path $batchDirectory "summary.json"
$runsDirectory = Join-Path $batchDirectory "runs"
$scenarioArchive = Join-Path $batchDirectory "scenarios"
$composePrefix = @("--env-file", $composeEnv, "--file", $composeFile)
$python = (Get-Command python -ErrorAction Stop).Source
$resolvedReports = @()

function Invoke-BatchPython {
    param([string[]]$Arguments)
    & $python @Arguments
    if ($LASTEXITCODE -ne 0) {
        throw "Batch parity validation command failed."
    }
}

function Test-StackReady {
    $null = & docker info --format "{{.ServerVersion}}" 2>$null
    if ($LASTEXITCODE -ne 0) { return $false }

    foreach ($service in @("namenode", "datanode", "spark-master", "spark-worker", "spark-client")) {
        $containerId = & docker compose @composePrefix ps --status running -q $service 2>$null
        if ($LASTEXITCODE -ne 0 -or -not $containerId) { return $false }
    }

    $safeMode = & docker compose @composePrefix exec -T --user hadoop namenode hdfs dfsadmin -safemode get 2>$null
    if ($LASTEXITCODE -ne 0 -or ($safeMode -join " ") -notmatch "Safe mode is OFF") { return $false }
    $dataNodeReport = & docker compose @composePrefix exec -T --user hadoop namenode hdfs dfsadmin -report 2>$null
    if ($LASTEXITCODE -ne 0 -or ($dataNodeReport -join " ") -notmatch "Live datanodes \(1\)") { return $false }

    $workerCheck = "import json,urllib.request; d=json.load(urllib.request.urlopen('http://spark-master:8080/json/', timeout=3)); raise SystemExit(0 if len([w for w in d.get('workers',[]) if w.get('state')=='ALIVE'])==1 else 1)"
    & docker compose @composePrefix exec -T spark-client python3 -c $workerCheck *> $null
    return ($LASTEXITCODE -eq 0)
}

function Wait-StackReady {
    param([int]$TimeoutSeconds = 300)
    $deadline = [DateTime]::UtcNow.AddSeconds($TimeoutSeconds)
    while ([DateTime]::UtcNow -lt $deadline) {
        if (Test-StackReady) { return $true }
        Start-Sleep -Seconds 4
    }
    return $false
}

try {
    if ($ExperimentReports.Count -ne 2) {
        throw "Exactly two annual experiment reports are required."
    }
    foreach ($report in $ExperimentReports) {
        $candidate = if ([IO.Path]::IsPathRooted($report)) { $report } else { Join-Path $repoRoot $report }
        if (-not (Test-Path -LiteralPath $candidate -PathType Leaf)) {
            throw "An annual experiment report is missing."
        }
        $resolvedReports += (Resolve-Path -LiteralPath $candidate).Path
    }
    if (-not (Test-Path -LiteralPath $composeFile -PathType Leaf) -or
        -not (Test-Path -LiteralPath $composeEnv -PathType Leaf)) {
        throw "Spark/HDFS Compose files are missing."
    }
    $dockerSettingsPath = Join-Path $env:APPDATA "Docker\settings-store.json"
    if (-not (Test-Path -LiteralPath $dockerSettingsPath -PathType Leaf)) {
        throw "Docker Desktop storage location cannot be verified."
    }
    $dockerSettings = Get-Content -LiteralPath $dockerSettingsPath -Raw | ConvertFrom-Json
    if (-not ([string]$dockerSettings.CustomWslDistroDir).StartsWith("D:\", [StringComparison]::OrdinalIgnoreCase)) {
        throw "Docker Desktop WSL data is not confirmed on D:."
    }
    if ((Get-PSDrive -Name D).Free -lt 8GB) {
        throw "D: has less than 8 GB free; refusing to run the Spark/HDFS batch."
    }
    $null = & docker info --format "{{.ServerVersion}}" 2>$null
    if ($LASTEXITCODE -ne 0) {
        throw "Docker Engine is unavailable. Start Docker Desktop manually, then rerun this script."
    }
    & docker compose @composePrefix config --quiet
    if ($LASTEXITCODE -ne 0) { throw "Docker Compose configuration is invalid." }

    Push-Location $repoRoot
    $env:PYTHONPATH = Join-Path $repoRoot "src"
    try {
        Invoke-BatchPython -Arguments @(
            "-m", "project_health.bigdata.batch_parity", "prepare",
            "--experiment-reports", $resolvedReports[0], $resolvedReports[1],
            "--processed-root", "data/processed", "--curated-root", "data/curated",
            "--output-dir", $batchDirectory, "--batch-id", $batchId
        )

        $infrastructureReady = $true
        try {
            & docker compose @composePrefix up --pull never -d namenode datanode spark-master spark-worker spark-client
            if ($LASTEXITCODE -ne 0 -or -not (Wait-StackReady)) { $infrastructureReady = $false }
        }
        catch {
            $infrastructureReady = $false
        }

        $scenarioStatus = if ($infrastructureReady) { "success" } else { "failed" }
        $scenarioError = if ($infrastructureReady) { $null } else { "environment_unavailable" }
        $scenarioRoot = Join-Path $reportRoot "scenarios\$scenarioId"
        if ($infrastructureReady) {
          try {
            & (Join-Path $PSScriptRoot "run_spark_hdfs_scenarios.ps1") -ScenarioId $scenarioId
            $sourceSummary = Join-Path $scenarioRoot "summary.json"
            if (-not (Test-Path -LiteralPath $sourceSummary -PathType Leaf)) {
                throw "Synthetic scenario runner did not produce its success summary."
            }
            $scenarioPayload = Get-Content -LiteralPath $sourceSummary -Raw | ConvertFrom-Json
            if ($scenarioPayload.status -ne "success") { throw "Synthetic scenario summary did not pass." }
            Copy-Item -LiteralPath $sourceSummary -Destination (Join-Path $scenarioArchive "summary.json")
            $scenarioReports = Join-Path $scenarioArchive "reports"
            $null = New-Item -ItemType Directory -Path $scenarioReports -Force
            foreach ($caseName in @("temporal", "sparse")) {
                Copy-Item -LiteralPath (Join-Path $scenarioRoot "reports\$caseName.json") `
                    -Destination (Join-Path $scenarioReports "$caseName.json")
            }
          }
          catch {
              $scenarioStatus = "failed"
              $scenarioError = "scenario_validation_failed"
              if (-not (Test-StackReady)) { $scenarioError = "environment_unavailable" }
          }
        }

        $batchPayload = Get-Content -LiteralPath $batchManifest -Raw | ConvertFrom-Json
        $executionItems = @()
        $environmentFailed = $scenarioStatus -ne "success"
        foreach ($item in $batchPayload.items) {
            $runStatus = "success"
            $errorCategory = $null
            $reportRelative = $null
            $repositoryName = ($item.repo -split "/")[-1]
            if ($environmentFailed) {
                $runStatus = "skipped"
                $errorCategory = if ($scenarioError -eq "environment_unavailable") { "environment_unavailable" } else { "scenario_validation_failed" }
            }
            else {
                try {
                    & (Join-Path $PSScriptRoot "run_spark_hdfs_parity.ps1") `
                        -Repository $item.repo -RunId $item.source_run_id -Plan plan29 `
                        -ReportSubdirectory "batches/$batchId/runs"
                    $matches = @(Get-ChildItem -LiteralPath $runsDirectory -File -Filter "$repositoryName-$($item.source_run_id)-*.json")
                    if ($matches.Count -ne 1) {
                        $runStatus = "failed"
                        $errorCategory = "missing_report"
                    }
                    else {
                        $reportRelative = "runs/$($matches[0].Name)"
                        $runReport = Get-Content -LiteralPath $matches[0].FullName -Raw | ConvertFrom-Json
                        if ($runReport.status -ne "success" -or $runReport.mismatch_count -ne 0) {
                            $runStatus = "failed"
                            $errorCategory = "parity_mismatch"
                        }
                    }
                }
                catch {
                    $runStatus = "failed"
                    $errorCategory = "runner_failed"
                    $matches = @(Get-ChildItem -LiteralPath $runsDirectory -File -Filter "$repositoryName-$($item.source_run_id)-*.json")
                    if ($matches.Count -eq 1) { $reportRelative = "runs/$($matches[0].Name)" }
                }
                if ($runStatus -ne "success" -and -not (Test-StackReady)) {
                    $environmentFailed = $true
                    $runStatus = "failed"
                    $errorCategory = "environment_unavailable"
                }
            }
            $executionItems += [pscustomobject]@{
                year = [int]$item.year
                repo = [string]$item.repo
                source_run_id = [string]$item.source_run_id
                status = $runStatus
                report_file = $reportRelative
                error_category = $errorCategory
            }
        }

        $execution = [ordered]@{
            schema_version = 1
            batch_id = $batchId
            scenario_status = $scenarioStatus
            scenario_summary_file = if ($scenarioStatus -eq "success") { "scenarios/summary.json" } else { $null }
            scenario_error_category = $scenarioError
            items = $executionItems
        }
        $partialExecution = "$executionFile.partial"
        $execution | ConvertTo-Json -Depth 12 | Set-Content -LiteralPath $partialExecution -Encoding utf8
        Move-Item -LiteralPath $partialExecution -Destination $executionFile

        Invoke-BatchPython -Arguments @(
            "-m", "project_health.bigdata.batch_parity", "finalize",
            "--batch-manifest", $batchManifest, "--execution-file", $executionFile,
            "--experiment-reports", $resolvedReports[0], $resolvedReports[1],
            "--processed-root", "data/processed", "--curated-root", "data/curated",
            "--output-file", $summaryFile
        )
        $result = Get-Content -LiteralPath $summaryFile -Raw | ConvertFrom-Json
        Write-Host "Spark/HDFS batch $batchId`: $($result.status)"
        Write-Host "Runs: $($result.success_count) success, $($result.failure_count) failed, $($result.skipped_count) skipped"
        Write-Host "Compared months: $($result.compared_period_count)/120; mismatched periods/fields: $($result.mismatch_period_count)/$($result.mismatch_field_count)"
        Write-Host "Summary: data/reports/spark_hdfs/batches/$batchId/summary.json"
        Write-Host "Docker named volumes and HDFS attempts were preserved. No cleanup was performed."
        if ($result.status -ne "success") { exit 1 }
    }
    finally {
        Pop-Location
    }
}
finally {
    [Environment]::SetEnvironmentVariable("PYTHONPATH", $pythonPathBefore, "Process")
}
