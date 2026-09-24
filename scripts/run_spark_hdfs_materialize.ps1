[CmdletBinding()]
param(
    [string]$Repository = "fastapi/fastapi",
    [string]$RunId = "20260920T132244454524Z"
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$repoRoot = Split-Path -Parent $PSScriptRoot
$composeFile = Join-Path $repoRoot "docker-compose.spark-hdfs.yml"
$composeEnv = Join-Path $repoRoot "docker\spark-hdfs\compose.env"
$parts = $Repository.Split("/")
if ($Repository -notmatch '^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$' -or
    $parts.Count -ne 2 -or $parts -contains "." -or $parts -contains ".." -or
    $RunId -notmatch '^\d{8}T\d{12}Z$') {
    throw "Repository or RunId is not a safe identifier."
}

$repoSlug = $Repository.Replace("/", "__")
$processedRun = Join-Path $repoRoot "data\processed\$repoSlug\$RunId"
$referenceRun = Join-Path $repoRoot "data\curated\$repoSlug\$RunId"
$sparkRun = Join-Path $repoRoot "data\spark-curated\$repoSlug\$RunId"
$inputFiles = @("commits.jsonl", "issues.jsonl", "pull_requests.jsonl", "contributors.jsonl", "releases.jsonl", "manifest.json")
$referenceFiles = @("summary.json", "metrics.jsonl", "health.json", "health-calibrated.json")
$inputHashes = @{}
$referenceHashes = @{}

foreach ($path in @($composeFile, $composeEnv)) {
    if (-not (Test-Path -LiteralPath $path -PathType Leaf)) {
        throw "Required Docker Compose configuration is missing."
    }
}
if (-not (Test-Path -LiteralPath $processedRun -PathType Container) -or
    -not (Test-Path -LiteralPath $referenceRun -PathType Container)) {
    throw "The requested processed run or Python reference run is missing."
}
if (Test-Path -LiteralPath $sparkRun) {
    throw "Spark output already exists; refusing to overwrite it."
}
foreach ($fileName in $inputFiles) {
    $file = Join-Path $processedRun $fileName
    if (-not (Test-Path -LiteralPath $file -PathType Leaf)) {
        throw "The processed run is missing a required input file."
    }
    $inputHashes[$fileName] = (Get-FileHash -LiteralPath $file -Algorithm SHA256).Hash
}
foreach ($fileName in $referenceFiles) {
    $file = Join-Path $referenceRun $fileName
    if (-not (Test-Path -LiteralPath $file -PathType Leaf)) {
        throw "The Python reference run is missing a required result file."
    }
    $referenceHashes[$fileName] = (Get-FileHash -LiteralPath $file -Algorithm SHA256).Hash
}
$sourceManifest = Get-Content -LiteralPath (Join-Path $processedRun "manifest.json") -Raw | ConvertFrom-Json
$referenceSummary = Get-Content -LiteralPath (Join-Path $referenceRun "summary.json") -Raw | ConvertFrom-Json
if ($sourceManifest.schema_version -ne 1 -or $sourceManifest.status -ne "success" -or
    $sourceManifest.repo -ne $Repository -or $sourceManifest.source_run_id -ne $RunId -or
    $null -eq $sourceManifest.window.start -or $null -eq $sourceManifest.window.end_exclusive -or
    $referenceSummary.repo -ne $Repository -or $referenceSummary.source_run_id -ne $RunId -or
    $referenceSummary.period_count -ne 12) {
    throw "Processed manifest or Python reference identity/window is invalid."
}

$dockerSettingsPath = Join-Path $env:APPDATA "Docker\settings-store.json"
if (-not (Test-Path -LiteralPath $dockerSettingsPath -PathType Leaf)) {
    throw "Docker Desktop storage location cannot be verified. Check Settings > Resources > Advanced."
}
$dockerSettings = Get-Content -LiteralPath $dockerSettingsPath -Raw | ConvertFrom-Json
$wslDataDirectory = [string]$dockerSettings.CustomWslDistroDir
if (-not $wslDataDirectory.StartsWith("D:\", [StringComparison]::OrdinalIgnoreCase)) {
    throw "Docker Desktop WSL data is not confirmed on D:. Move it manually, then rerun this script."
}
if ((Get-PSDrive -Name D).Free -lt 8GB) {
    throw "D: has less than 8 GB free; refusing to start Docker services."
}
$null = & docker info --format "{{.ServerVersion}}" 2>$null
if ($LASTEXITCODE -ne 0) {
    throw "Docker Engine is unavailable. Start Docker Desktop manually, then rerun this script."
}

$composeArgs = @("--env-file", $composeEnv, "--file", $composeFile)
$null = & docker compose @composeArgs config --quiet
if ($LASTEXITCODE -ne 0) {
    throw "Docker Compose configuration is invalid."
}

$attemptId = [DateTime]::UtcNow.ToString("yyyyMMdd'T'HHmmssfff'Z'", [Globalization.CultureInfo]::InvariantCulture)
$hdfsPath = "/project-health/plan30/$attemptId/$repoSlug/$RunId"
$hdfsUri = "hdfs://namenode:8020$hdfsPath"
$containerReference = "/workspace/expected/$repoSlug/$RunId"
$containerOutput = "/workspace/spark-curated/$repoSlug/$RunId"

function Invoke-Compose {
    param([string[]]$ComposeArguments)

    & docker compose @composeArgs @ComposeArguments
    if ($LASTEXITCODE -ne 0) {
        throw "Docker Compose command failed."
    }
}

Write-Host "Spark materialization attempt: $attemptId"
Write-Host "HDFS input: $hdfsPath"
Write-Host "Spark output: data/spark-curated/$repoSlug/$RunId"
Invoke-Compose -ComposeArguments @("up", "--pull", "never", "-d", "namenode", "datanode", "spark-master", "spark-worker", "spark-client")

$deadline = [DateTime]::UtcNow.AddMinutes(4)
$nameNodeReady = $false
while ([DateTime]::UtcNow -lt $deadline) {
    $safeModeStatus = & docker compose @composeArgs exec -T --user hadoop namenode hdfs dfsadmin -safemode get 2>$null
    if ($LASTEXITCODE -eq 0 -and ($safeModeStatus -join " ") -match "Safe mode is OFF") {
        $nameNodeReady = $true
        break
    }
    Start-Sleep -Seconds 3
}
if (-not $nameNodeReady) { throw "NameNode did not become ready within four minutes." }

$deadline = [DateTime]::UtcNow.AddMinutes(2)
$dataNodeReady = $false
while ([DateTime]::UtcNow -lt $deadline) {
    $report = & docker compose @composeArgs exec -T --user hadoop namenode hdfs dfsadmin -report 2>$null
    if ($LASTEXITCODE -eq 0 -and ($report -join [Environment]::NewLine) -match "Live datanodes \(1\)") {
        $dataNodeReady = $true
        break
    }
    Start-Sleep -Seconds 3
}
if (-not $dataNodeReady) { throw "HDFS does not report exactly one live DataNode." }

$deadline = [DateTime]::UtcNow.AddMinutes(2)
$workerCheck = "import json,urllib.request; d=json.load(urllib.request.urlopen('http://spark-master:8080/json/', timeout=3)); w=[x for x in d.get('workers',[]) if x.get('state')=='ALIVE']; raise SystemExit(0 if len(w)==1 else 1)"
$workerReady = $false
while ([DateTime]::UtcNow -lt $deadline) {
    & docker compose @composeArgs exec -T spark-client python3 -c $workerCheck *> $null
    if ($LASTEXITCODE -eq 0) { $workerReady = $true; break }
    Start-Sleep -Seconds 3
}
if (-not $workerReady) { throw "Spark Master does not report exactly one live Worker." }

& docker compose @composeArgs exec -T --user hadoop namenode hdfs dfs -test -e $hdfsPath *> $null
if ($LASTEXITCODE -eq 0) { throw "HDFS destination already exists; refusing to overwrite it." }
if ($LASTEXITCODE -ne 1) { throw "Unable to verify whether the HDFS destination exists." }
Invoke-Compose -ComposeArguments @("exec", "-T", "--user", "hadoop", "namenode", "hdfs", "dfs", "-mkdir", "-p", $hdfsPath)
foreach ($fileName in $inputFiles) {
    Invoke-Compose -ComposeArguments @("exec", "-T", "--user", "hadoop", "namenode", "hdfs", "dfs", "-put", "/processed/$repoSlug/$RunId/$fileName", "$hdfsPath/$fileName")
}

$sparkArguments = @(
    "exec", "-T", "spark-client", "/opt/spark/bin/spark-submit",
    "--master", "spark://spark-master:7077",
    "--driver-memory", "512m",
    "--conf", "spark.driver.host=spark-client",
    "--conf", "spark.driver.bindAddress=0.0.0.0",
    "--conf", "spark.executor.cores=1",
    "--conf", "spark.executor.memory=512m",
    "/workspace/spark_hdfs_materialize_entry.py",
    "--input-dir", $hdfsUri,
    "--reference-run", $containerReference,
    "--output-dir", $containerOutput,
    "--model-config", "/workspace/config/health_models.json",
    "--master", "spark://spark-master:7077"
)
Invoke-Compose -ComposeArguments $sparkArguments

if (-not (Test-Path -LiteralPath $sparkRun -PathType Container)) {
    throw "Spark metrics materialization did not publish the output directory."
}
$sparkManifestPath = Join-Path $sparkRun "spark_manifest.json"
$sparkManifestText = Get-Content -LiteralPath $sparkManifestPath -Raw
if ($sparkManifestText -match '(?i)(gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|"(?:password|token)"\s*:|[A-Z]:\\|hdfs://)') {
    throw "Spark materialization manifest contains a sensitive value or absolute path."
}
$sparkManifest = $sparkManifestText | ConvertFrom-Json
if ($sparkManifest.status -ne "success" -or $sparkManifest.repo -ne $Repository -or
    $sparkManifest.source_run_id -ne $RunId -or $sparkManifest.mismatch_count -ne 0 -or
    $sparkManifest.compared_period_count -ne 12 -or
    ($sparkManifest.compared_fields -join ",") -ne "commit_count,issue_opened_count,issue_closed_count,pr_opened_count,pr_closed_count,pr_merged_count,pr_merge_rate,active_contributor_count,release_count,issue_closed_duration_sample_count,issue_closed_median_days,pr_merged_duration_sample_count,pr_merged_median_days") {
    throw "Spark manifest does not show a successful 12-month, 13-field comparison."
}
foreach ($fileName in @("health.json", "health-calibrated.json")) {
    $referenceHealth = Get-Content -LiteralPath (Join-Path $referenceRun $fileName) -Raw | ConvertFrom-Json
    $sparkHealth = Get-Content -LiteralPath (Join-Path $sparkRun $fileName) -Raw | ConvertFrom-Json
    foreach ($field in @("overall_score", "overall_level", "latest_score", "latest_period", "period_count", "scored_period_count")) {
        if ($referenceHealth.$field -ne $sparkHealth.$field) {
            throw "Spark health output differs from the Python reference."
        }
    }
    $referenceTrend = ConvertTo-Json -InputObject $referenceHealth.trend -Depth 10 -Compress
    $sparkTrend = ConvertTo-Json -InputObject $sparkHealth.trend -Depth 10 -Compress
    if ($referenceTrend -cne $sparkTrend) {
        throw "Spark health trend differs from the Python reference."
    }
    $referencePeriods = ConvertTo-Json -InputObject @($referenceHealth.periods) -Depth 50 -Compress
    $sparkPeriods = ConvertTo-Json -InputObject @($sparkHealth.periods) -Depth 50 -Compress
    if ($referencePeriods -cne $sparkPeriods) {
        throw "Monthly Spark health periods differ from the Python reference."
    }
}

foreach ($fileName in $inputFiles) {
    $current = (Get-FileHash -LiteralPath (Join-Path $processedRun $fileName) -Algorithm SHA256).Hash
    if ($current -ne $inputHashes[$fileName]) { throw "Processed source changed during materialization." }
}
foreach ($fileName in $referenceFiles) {
    $current = (Get-FileHash -LiteralPath (Join-Path $referenceRun $fileName) -Algorithm SHA256).Hash
    if ($current -ne $referenceHashes[$fileName]) { throw "Python reference changed during materialization." }
}

$previousCuratedRoot = $env:CURATED_DATA_ROOT
$previousPythonPath = $env:PYTHONPATH
try {
    $env:CURATED_DATA_ROOT = Join-Path $repoRoot "data\spark-curated"
    $env:PYTHONPATH = Join-Path $repoRoot "src"
    @"
from fastapi.testclient import TestClient
from project_health.api.main import app

with TestClient(app) as client:
    runs = client.get("/api/v1/runs")
    assert runs.status_code == 200, runs.text
    assert any(item["repo"] == "$Repository" and item["source_run_id"] == "$RunId" for item in runs.json()["items"])
    project_prefix = "/api/v1/projects/$($parts[0])/$($parts[1])/runs/$RunId"
    summary = client.get(project_prefix + "/summary")
    metrics = client.get(project_prefix + "/metrics")
    assert summary.status_code == 200 and summary.json()["period_count"] == 12, summary.text
    assert metrics.status_code == 200 and metrics.json()["period_count"] == 12, metrics.text
    for model in ("baseline-v1", "calibrated-v1"):
        response = client.get(project_prefix + "/health", params={"model": model})
        assert response.status_code == 200, response.text
        assert response.json()["period_count"] == 12
print("API read-only checks passed for both health models.")
"@ | python -
    if ($LASTEXITCODE -ne 0) { throw "FastAPI could not read the Spark curated output." }
}
finally {
    if ($null -eq $previousCuratedRoot) { Remove-Item Env:CURATED_DATA_ROOT -ErrorAction SilentlyContinue }
    else { $env:CURATED_DATA_ROOT = $previousCuratedRoot }
    if ($null -eq $previousPythonPath) { Remove-Item Env:PYTHONPATH -ErrorAction SilentlyContinue }
    else { $env:PYTHONPATH = $previousPythonPath }
}

Write-Host "Spark materialization passed: 12 months, 13 fields, both Python health models."
Write-Host "Inputs were unchanged; HDFS data and Docker volumes were preserved."
Write-Host "Do not run docker compose down -v, docker system prune, or HDFS format/cleanup."
