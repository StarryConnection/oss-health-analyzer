[CmdletBinding()]
param(
    [string]$Repository = "django/django",
    [string]$RunId = "20260911T010926765897Z",
    [ValidateSet("plan28", "plan29")]
    [string]$Plan = "plan28",
    [string]$ReportSubdirectory = ""
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$repoRoot = Split-Path -Parent $PSScriptRoot
$composeFile = Join-Path $repoRoot "docker-compose.spark-hdfs.yml"
$composeEnv = Join-Path $repoRoot "docker\spark-hdfs\compose.env"
$repositoryParts = $Repository.Split("/")
if ($Repository -notmatch '^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$' -or
    $repositoryParts.Count -ne 2 -or $repositoryParts -contains "." -or $repositoryParts -contains ".." -or
    $RunId -notmatch '^\d{8}T\d{12}Z$') {
    throw "Repository or RunId is not a safe identifier."
}
$repoSlug = $Repository.Replace("/", "__")
$processedRun = Join-Path $repoRoot "data\processed\$repoSlug\$RunId"
$expectedMetrics = Join-Path $repoRoot "data\curated\$repoSlug\$RunId\metrics.jsonl"
$reportDirectory = Join-Path $repoRoot "data\reports\spark_hdfs"
$containerReportDirectory = "/workspace/reports"
$reportParts = @()
if ($ReportSubdirectory) {
    $reportParts = $ReportSubdirectory.Split("/")
    if ($reportParts | Where-Object { $_ -notmatch '^[A-Za-z0-9][A-Za-z0-9._-]*$' -or $_ -in @(".", "..") }) {
        throw "ReportSubdirectory is not a safe relative path."
    }
    foreach ($part in $reportParts) {
        $reportDirectory = Join-Path $reportDirectory $part
        $containerReportDirectory = "$containerReportDirectory/$part"
    }
}
$sourceRunId = $RunId
$attemptId = [DateTime]::UtcNow.ToString("yyyyMMdd'T'HHmmssfff'Z'", [Globalization.CultureInfo]::InvariantCulture)
$repositoryName = $repositoryParts[1]
$reportName = "$repositoryName-$RunId-$attemptId.json"
$reportFile = Join-Path $reportDirectory $reportName
$containerReportFile = "$containerReportDirectory/$reportName"
$reportRelativeDisplay = (@($reportParts) + $reportName) -join "/"
$hdfsPath = "/project-health/$Plan/$attemptId/$repoSlug/$sourceRunId"
$hdfsUri = "hdfs://namenode:8020$hdfsPath"
$inputFiles = @("commits.jsonl", "issues.jsonl", "pull_requests.jsonl", "contributors.jsonl", "releases.jsonl", "manifest.json")
$expectedFields = @(
    "commit_count", "issue_opened_count", "issue_closed_count", "pr_opened_count",
    "pr_closed_count", "pr_merged_count", "pr_merge_rate", "active_contributor_count",
    "release_count", "issue_closed_duration_sample_count", "issue_closed_median_days",
    "pr_merged_duration_sample_count", "pr_merged_median_days"
)
$sourceHashes = @{}

if (-not (Test-Path -LiteralPath $composeFile -PathType Leaf) -or
    -not (Test-Path -LiteralPath $composeEnv -PathType Leaf)) {
    throw "Spark/HDFS Compose files are missing."
}
if (-not (Test-Path -LiteralPath $processedRun -PathType Container) -or
    -not (Test-Path -LiteralPath $expectedMetrics -PathType Leaf)) {
    throw "The requested processed run or its curated metrics are missing."
}
if (Test-Path -LiteralPath $reportFile) {
    throw "The unique parity report path already exists; refusing to overwrite it."
}
foreach ($fileName in $inputFiles) {
    $sourceFile = Join-Path $processedRun $fileName
    if (-not (Test-Path -LiteralPath $sourceFile -PathType Leaf)) {
        throw "The requested processed run is missing $fileName."
    }
    $sourceHashes[$fileName] = (Get-FileHash -LiteralPath $sourceFile -Algorithm SHA256).Hash
}
$expectedMetricsHash = (Get-FileHash -LiteralPath $expectedMetrics -Algorithm SHA256).Hash
$sourceManifest = Get-Content -LiteralPath (Join-Path $processedRun "manifest.json") -Raw | ConvertFrom-Json
if ($sourceManifest.schema_version -ne 1 -or $sourceManifest.status -ne "success" -or
    $sourceManifest.repo -ne $Repository -or $sourceManifest.source_run_id -ne $RunId -or
    $null -eq $sourceManifest.window.start -or $null -eq $sourceManifest.window.end_exclusive) {
    throw "Processed manifest does not match the requested successful repository run and collection window."
}

$dockerSettingsPath = Join-Path $env:APPDATA "Docker\settings-store.json"
if (-not (Test-Path -LiteralPath $dockerSettingsPath -PathType Leaf)) {
    throw "Docker Desktop storage location cannot be verified. Check Settings > Resources > Advanced before continuing."
}
$dockerSettings = Get-Content -LiteralPath $dockerSettingsPath -Raw | ConvertFrom-Json
$wslDataDirectory = [string]$dockerSettings.CustomWslDistroDir
if (-not $wslDataDirectory.StartsWith("D:\", [StringComparison]::OrdinalIgnoreCase)) {
    throw "Docker Desktop WSL data is not confirmed on D:. Move it manually, then rerun this script."
}
$freeBytes = (Get-PSDrive -Name D).Free
if ($freeBytes -lt 8GB) {
    throw "D: has less than 8 GB free; refusing to pull images or create volumes."
}

$null = & docker info --format "{{.ServerVersion}}" 2>$null
if ($LASTEXITCODE -ne 0) {
    throw "Docker Engine is unavailable. Start Docker Desktop manually, then rerun this script."
}

function Invoke-Compose {
    param([string[]]$ComposeArguments)

    & docker compose --env-file $composeEnv --file $composeFile @ComposeArguments
    if ($LASTEXITCODE -ne 0) {
        throw "Docker Compose failed: docker compose $($ComposeArguments -join ' ')"
    }
}

$null = New-Item -ItemType Directory -Path $reportDirectory -Force
$composePrefix = @("--env-file", $composeEnv, "--file", $composeFile)
$null = & docker compose @composePrefix config --quiet
if ($LASTEXITCODE -ne 0) {
    throw "Docker Compose configuration is invalid."
}

Write-Host "Attempt: $attemptId"
Write-Host "HDFS destination: $hdfsPath"
Write-Host "Report: data/reports/spark_hdfs/$reportRelativeDisplay"
Invoke-Compose -ComposeArguments @("up", "--pull", "never", "-d", "namenode", "datanode", "spark-master", "spark-worker", "spark-client")

$deadline = [DateTime]::UtcNow.AddMinutes(4)
$nameNodeReady = $false
while ([DateTime]::UtcNow -lt $deadline) {
    $safeModeStatus = & docker compose @composePrefix exec -T --user hadoop namenode hdfs dfsadmin -safemode get 2>$null
    if ($LASTEXITCODE -eq 0 -and ($safeModeStatus -join " ") -match "Safe mode is OFF") {
        $nameNodeReady = $true
        break
    }
    Start-Sleep -Seconds 3
}
if (-not $nameNodeReady) {
    throw "NameNode did not become ready within four minutes."
}

$deadline = [DateTime]::UtcNow.AddMinutes(2)
$dataNodeReady = $false
while ([DateTime]::UtcNow -lt $deadline) {
    $dataNodeReport = & docker compose @composePrefix exec -T --user hadoop namenode hdfs dfsadmin -report 2>$null
    if ($LASTEXITCODE -eq 0 -and ($dataNodeReport -join [Environment]::NewLine) -match "Live datanodes \(1\)") {
        $dataNodeReady = $true
        break
    }
    Start-Sleep -Seconds 3
}
if (-not $dataNodeReady) {
    throw "HDFS does not report exactly one live DataNode."
}

$deadline = [DateTime]::UtcNow.AddMinutes(2)
$workerCheck = "import json,urllib.request; d=json.load(urllib.request.urlopen('http://spark-master:8080/json/', timeout=3)); w=[x for x in d.get('workers',[]) if x.get('state')=='ALIVE']; print('Alive Spark workers:',len(w)); raise SystemExit(0 if len(w)==1 else 1)"
$sparkWorkerReady = $false
while ([DateTime]::UtcNow -lt $deadline) {
    & docker compose @composePrefix exec -T spark-client python3 -c $workerCheck *> $null
    if ($LASTEXITCODE -eq 0) {
        $sparkWorkerReady = $true
        break
    }
    Start-Sleep -Seconds 3
}
if (-not $sparkWorkerReady) {
    throw "Spark Master does not report exactly one live Worker."
}

& docker compose @composePrefix exec -T --user hadoop namenode hdfs dfs -test -e $hdfsPath *> $null
$pathCheck = $LASTEXITCODE
if ($pathCheck -eq 0) {
    throw "The HDFS destination already exists; refusing to overwrite it."
}
if ($pathCheck -ne 1) {
    throw "Unable to verify whether the HDFS destination exists."
}
Invoke-Compose -ComposeArguments @("exec", "-T", "--user", "hadoop", "namenode", "hdfs", "dfs", "-mkdir", "-p", $hdfsPath)

foreach ($fileName in $inputFiles) {
    Invoke-Compose -ComposeArguments @("exec", "-T", "--user", "hadoop", "namenode", "hdfs", "dfs", "-put", "/processed/$repoSlug/$RunId/$fileName", "$hdfsPath/$fileName")
}

$hdfsListing = Invoke-Compose -ComposeArguments @("exec", "-T", "--user", "hadoop", "namenode", "hdfs", "dfs", "-ls", "-C", $hdfsPath)
$actualFiles = @($hdfsListing | ForEach-Object { ($_ -split "/")[-1] } | Sort-Object)
$expectedFiles = @($inputFiles | Sort-Object)
if (Compare-Object -ReferenceObject $expectedFiles -DifferenceObject $actualFiles) {
    throw "HDFS destination does not contain exactly the six expected input files."
}

Invoke-Compose -ComposeArguments @(
    "exec", "-T", "spark-client", "/opt/spark/bin/spark-submit",
    "--master", "spark://spark-master:7077",
    "--driver-memory", "512m",
    "--conf", "spark.driver.host=spark-client",
    "--conf", "spark.driver.bindAddress=0.0.0.0",
    "--conf", "spark.executor.cores=1",
    "--conf", "spark.executor.memory=512m",
    "/workspace/spark_hdfs_parity_entry.py",
    "--input-dir", $hdfsUri,
    "--expected-metrics", "/workspace/expected/$repoSlug/$RunId/metrics.jsonl",
    "--output-file", $containerReportFile,
    "--master", "spark://spark-master:7077"
)

if (-not (Test-Path -LiteralPath $reportFile -PathType Leaf)) {
    throw "Spark parity did not create the expected report file."
}
$reportText = Get-Content -LiteralPath $reportFile -Raw
if ($reportText -match '(?i)(gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|"(?:password|token)"\s*:|[A-Z]:\\)') {
    throw "The parity report contains a sensitive value or local absolute path."
}
$report = $reportText | ConvertFrom-Json
if ($report.status -ne "success" -or $report.mismatch_count -ne 0) {
    throw "Spark parity completed but did not pass; inspect the ignored report at data/reports/spark_hdfs/$reportName."
}
$actualFields = @($report.compared_fields)
if (($actualFields -join ",") -ne ($expectedFields -join ",") -or
    $report.period_count -ne 12 -or $report.repo -ne $Repository -or
    $report.source_run_id -ne $RunId) {
    throw "Spark parity report does not contain the expected 13 fields, 12 months, and run identity."
}
foreach ($fileName in $inputFiles) {
    $sourceFile = Join-Path $processedRun $fileName
    $currentHash = (Get-FileHash -LiteralPath $sourceFile -Algorithm SHA256).Hash
    if ($currentHash -ne $sourceHashes[$fileName]) {
        throw "Source input changed during parity execution: $fileName."
    }
}
if ((Get-FileHash -LiteralPath $expectedMetrics -Algorithm SHA256).Hash -ne $expectedMetricsHash) {
    throw "The curated expected metrics changed during parity execution."
}

$hadoopVersion = Invoke-Compose -ComposeArguments @("exec", "-T", "--user", "hadoop", "namenode", "hdfs", "version")
$sparkVersion = Invoke-Compose -ComposeArguments @("exec", "-T", "spark-client", "/opt/spark/bin/spark-submit", "--version") 2>&1

Write-Host "Spark parity passed: $($report.compared_fields -join ', ')"
Write-Host "Compared periods: $($report.period_count); mismatches: $($report.mismatch_count)"
Write-Host "Spark master: $($report.master)"
Write-Host "HDFS input: $hdfsUri"
Write-Host "Hadoop version: $($hadoopVersion -join '; ')"
Write-Host "Spark version: $($sparkVersion -join '; ')"
Write-Host "Source SHA-256 values remained unchanged."
Write-Host "HDFS and Docker volumes were preserved. Do not use docker compose down -v or docker system prune."
