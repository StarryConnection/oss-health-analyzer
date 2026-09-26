<#
.SYNOPSIS
Loads validated experiment reports into the isolated Hive v2 warehouse and compares query results.

.DESCRIPTION
Uses the Plan 33 Hive Compose topology but writes only to the v2 database and HDFS attempt path.
Without ExperimentReports, the two successful 2024/2025 reports are selected. Explicit reports
must be JSON files below data/reports/experiments. Docker Engine and D: storage preflight runs
before any image pull or service startup. Existing volumes and attempts are never removed.

.PARAMETER AttemptId
Optional unique attempt label. Existing staging, report, or HDFS attempt paths are rejected.

.PARAMETER DockerDiskImageLocation
Optional confirmed Docker Desktop data directory, which must exist on D:.

.PARAMETER ExperimentReports
One or more successful experiment report paths below data/reports/experiments.

.EXAMPLE
.\scripts\run_hive_warehouse.ps1

.EXAMPLE
.\scripts\run_hive_warehouse.ps1 -ExperimentReports @(
    'data\reports\experiments\health-v1-2024.json',
    'data\reports\experiments\health-v1-2025-final.json'
)
#>
[CmdletBinding()]
param(
    [string]$AttemptId,
    [string]$DockerDiskImageLocation,
    [string[]]$ExperimentReports
)

$ErrorActionPreference = "Stop"
Set-StrictMode -Version Latest

$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$composeFile = Join-Path $repoRoot "docker-compose.hive.yml"
$environmentFile = Join-Path $repoRoot "docker\hive\.env"
$environmentExample = Join-Path $repoRoot "docker\hive\.env.example"
$jdbcJar = Join-Path $repoRoot "docker\hive\lib\postgresql-42.7.5.jar"
$createTablesSql = Join-Path $repoRoot "docker\hive\sql\10_create_tables_v2.sql"
$verifyTablesSql = Join-Path $repoRoot "docker\hive\sql\15_verify_tables_v2.sql"
$pythonModule = "project_health.bigdata.hive_warehouse_cli"
$hiveRoot = "hdfs://namenode:8020/project-health/hive-v2"
$started = $false
$failureCode = 0
$previousPythonPath = $env:PYTHONPATH
$previousStageRoot = $env:HIVE_STAGE_ROOT
$previousConfigRoot = $env:HIVE_CONFIG_ROOT
$stageDirectory = $null
$currentStage = 'initialization'

function Stop-HiveRun([string]$Message) {
    throw $Message
}

function Invoke-Docker([string[]]$Arguments) {
    $previousPreference = $ErrorActionPreference
    try {
        $ErrorActionPreference = 'Continue'
        $result = @(& docker @Arguments 2>$null)
        $exitCode = $LASTEXITCODE
    } finally {
        $ErrorActionPreference = $previousPreference
    }
    if ($exitCode -ne 0) {
        Stop-HiveRun "A Docker command failed during $script:currentStage (exit $exitCode). Sensitive command details were suppressed."
    }
    return $result
}

function Invoke-Compose([string[]]$Arguments) {
    $base = @("compose", "--env-file", $environmentFile, "-f", $composeFile)
    return Invoke-Docker ($base + $Arguments)
}

function Test-DockerDriveD([string]$ConfirmedLocation) {
    $registryRoot = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Lxss"
    $registryLocations = [System.Collections.Generic.List[string]]::new()
    $settingsLocations = [System.Collections.Generic.List[string]]::new()
    if (Test-Path -LiteralPath $registryRoot) {
        foreach ($key in (Get-ChildItem -LiteralPath $registryRoot -ErrorAction SilentlyContinue)) {
            $entry = Get-ItemProperty -LiteralPath $key.PSPath -ErrorAction SilentlyContinue
            if (-not $entry) { continue }
            $distributionProperty = $entry.PSObject.Properties['DistributionName']
            $basePathProperty = $entry.PSObject.Properties['BasePath']
            if ($distributionProperty -and $distributionProperty.Value -match "(?i)dockerdesktopwsl|docker-desktop-data") {
                if ($basePathProperty -and $basePathProperty.Value -is [string]) {
                    $registryLocations.Add($basePathProperty.Value)
                }
            }
        }
    }

    $settingsCandidates = @(
        (Join-Path $env:APPDATA "Docker\settings-store.json"),
        (Join-Path $env:APPDATA "Docker\settings.json"),
        (Join-Path $env:LOCALAPPDATA "Docker\settings-store.json")
    )
    foreach ($settingsPath in $settingsCandidates) {
        if (Test-Path -LiteralPath $settingsPath -PathType Leaf) {
            try {
                $settingsText = [System.IO.File]::ReadAllText($settingsPath)
                foreach ($match in [regex]::Matches($settingsText, '"(?:diskImageLocation|diskImagePath)"\s*:\s*"([^"]+)"')) {
                    $settingsLocations.Add($match.Groups[1].Value.Replace('\\', '\'))
                }
            } catch {
                # A malformed or locked settings file cannot be used as proof of disk location.
            }
        }
    }

    $candidateLocations = if ($ConfirmedLocation) {
        @($ConfirmedLocation)
    } elseif ($settingsLocations.Count -gt 0) {
        $settingsLocations
    } else {
        $registryLocations
    }
    $uniqueLocations = @($candidateLocations | Where-Object { $_ } | Select-Object -Unique)
    if ($uniqueLocations.Count -eq 0) {
        Stop-HiveRun "Docker Desktop's data location could not be verified; no images or volumes were created."
    }
    foreach ($location in $uniqueLocations) {
        if ($location -notmatch '(?i)^D:\\') {
            Stop-HiveRun "Docker Desktop data is not confirmed on D:; no images or volumes were created."
        }
        if (-not (Test-Path -LiteralPath $location)) {
            Stop-HiveRun "The configured Docker data location is not available; no images or volumes were created."
        }
    }
    $drive = [System.IO.DriveInfo]::new('D:\')
    if ($drive.AvailableFreeSpace -lt 12GB) {
        Stop-HiveRun "D: has less than 12 GB free; image pulls and volume creation were not started."
    }
}

function Resolve-ExperimentReportInputs([string[]]$RequestedReports) {
    $experimentRoot = Join-Path $repoRoot 'data\reports\experiments'
    if (-not (Test-Path -LiteralPath $experimentRoot -PathType Container)) {
        Stop-HiveRun "The local experiment report directory is unavailable."
    }
    if (-not $RequestedReports -or $RequestedReports.Count -eq 0) {
        $RequestedReports = @(
            'data\reports\experiments\health-v1-2024.json',
            'data\reports\experiments\health-v1-2025-final.json'
        )
    }
    $allowedRoot = (Resolve-Path -LiteralPath $experimentRoot).Path.TrimEnd('\') + '\'
    $resolvedReports = [System.Collections.Generic.List[string]]::new()
    foreach ($requested in $RequestedReports) {
        if (-not $requested) { Stop-HiveRun "An experiment report path is empty." }
        $candidate = if ([System.IO.Path]::IsPathRooted($requested)) {
            $requested
        } else {
            Join-Path $repoRoot $requested
        }
        if (-not (Test-Path -LiteralPath $candidate -PathType Leaf)) {
            Stop-HiveRun "A requested experiment report is unavailable."
        }
        $resolved = (Resolve-Path -LiteralPath $candidate).Path
        if (
            -not $resolved.StartsWith($allowedRoot, [System.StringComparison]::OrdinalIgnoreCase) -or
            [System.IO.Path]::GetExtension($resolved) -ne '.json' -or
            ((Get-Item -LiteralPath $candidate).Attributes -band [System.IO.FileAttributes]::ReparsePoint)
        ) {
            Stop-HiveRun "Explicit reports must be regular JSON files below data/reports/experiments."
        }
        $resolvedReports.Add($resolved)
    }
    if ($resolvedReports.Count -eq 0) { Stop-HiveRun "At least one experiment report is required." }
    return ,$resolvedReports.ToArray()
}

function Ensure-HiveCredentials {
    if (Test-Path -LiteralPath $environmentFile -PathType Leaf) {
        $values = @{}
        foreach ($line in [System.IO.File]::ReadAllLines($environmentFile)) {
            if ($line -match '^\s*([A-Z_]+)=(.*)$') {
                $values[$Matches[1]] = $Matches[2]
            }
        }
        if (
            $values.POSTGRES_DB -ne 'metastore_db' -or
            $values.POSTGRES_USER -ne 'hive' -or
            $values.POSTGRES_PASSWORD -notmatch '^[0-9a-f]{64}$'
        ) {
            Stop-HiveRun "docker/hive/.env is present but does not match the expected local credential format; it was left unchanged."
        }
        return
    }

    $random = New-Object byte[] 32
    $generator = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    try {
        $generator.GetBytes($random)
    } finally {
        $generator.Dispose()
    }
    $password = [BitConverter]::ToString($random).Replace('-', '').ToLowerInvariant()
    $content = "POSTGRES_DB=metastore_db`nPOSTGRES_USER=hive`nPOSTGRES_PASSWORD=$password`n"
    [System.IO.File]::WriteAllText($environmentFile, $content, [System.Text.UTF8Encoding]::new($false))
    $password = $null
    $random = $null
}

function Test-PostgresDriver([string]$Path) {
    if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) { return $false }
    try {
        Add-Type -AssemblyName System.IO.Compression.FileSystem
        $archive = [System.IO.Compression.ZipFile]::OpenRead($Path)
        try {
            return $null -ne $archive.GetEntry('org/postgresql/Driver.class')
        } finally {
            $archive.Dispose()
        }
    } catch {
        return $false
    }
}

function Ensure-PostgresDriver {
    if (Test-Path -LiteralPath $jdbcJar -PathType Leaf) {
        if (-not (Test-PostgresDriver $jdbcJar)) {
            Stop-HiveRun "The existing ignored PostgreSQL JDBC driver file is invalid; it was not overwritten."
        }
        return
    }
    $driverDirectory = Split-Path -Parent $jdbcJar
    New-Item -ItemType Directory -Path $driverDirectory -Force | Out-Null
    $temporaryDriver = Join-Path $driverDirectory (".postgresql-42.7.5-" + [guid]::NewGuid().ToString('N') + '.tmp')
    $previousSecurityProtocol = $null
    try {
        $previousSecurityProtocol = [System.Net.ServicePointManager]::SecurityProtocol
        [System.Net.ServicePointManager]::SecurityProtocol = [System.Net.SecurityProtocolType]::Tls12
        Invoke-WebRequest `
            -Uri 'https://repo.maven.apache.org/maven2/org/postgresql/postgresql/42.7.5/postgresql-42.7.5.jar' `
            -OutFile $temporaryDriver `
            -MaximumRedirection 2
        if (-not (Test-PostgresDriver $temporaryDriver)) {
            Stop-HiveRun "The downloaded PostgreSQL JDBC driver did not pass the JAR structure check."
        }
        Move-Item -LiteralPath $temporaryDriver -Destination $jdbcJar
    } catch {
        if (Test-Path -LiteralPath $temporaryDriver) {
            Remove-Item -LiteralPath $temporaryDriver -Force
        }
        Stop-HiveRun "Unable to prepare the pinned PostgreSQL JDBC driver; Docker services were not started."
    } finally {
        if ($null -ne $previousSecurityProtocol) {
            [System.Net.ServicePointManager]::SecurityProtocol = $previousSecurityProtocol
        }
    }
}

function Invoke-HiveStatement([string]$Statement) {
    $arguments = @(
        "compose", "--env-file", $environmentFile, "-f", $composeFile,
        "exec", "-e", "TERM=dumb", "-e", "JAVA_TOOL_OPTIONS=-Dorg.jline.terminal.dumb=true",
        "-T", "hiveserver2", "/opt/hive/bin/beeline",
        "-u", "jdbc:hive2://localhost:10000/default", "-n", "hive",
        "--silent=false", "-e", $Statement
    )
    $previousPreference = $ErrorActionPreference
    try {
        $ErrorActionPreference = 'Continue'
        $output = @(& docker @arguments 2>&1)
        $exitCode = $LASTEXITCODE
    } finally {
        $ErrorActionPreference = $previousPreference
    }
    $hasSqlError = @($output | Where-Object {
        ([string]$_) -match '(?i)Error: Error while|FAILED:|HiveSQLException|SQLException|SemanticException|ParseException'
    }).Count -gt 0
    if ($exitCode -ne 0 -or $hasSqlError) {
        $passwordLine = [System.IO.File]::ReadAllLines($environmentFile) |
            Where-Object { $_ -match '^POSTGRES_PASSWORD=' } |
            Select-Object -First 1
        $password = if ($passwordLine) { $passwordLine.Substring('POSTGRES_PASSWORD='.Length) } else { $null }
        $diagnostic = $output |
            ForEach-Object {
                $line = ([string]$_).Trim()
                if ($password) { $line = $line.Replace($password, '[REDACTED]') }
                $line = $line -replace '(?i)(password|passwd|token|secret)(\s*[:=]\s*)[^\s,;]+', '$1$2[REDACTED]'
                $line = $line -replace '(?i)\b[A-Z]:\\[^\s,;]+', '[LOCAL_PATH]'
                $line
            } |
            Where-Object {
                $_ -match '(?i)ERROR|Exception|FAILED|invalid|cannot|refused|not found' -and
                $_ -notmatch '(?i)jdbc:|password|token|secret'
            } |
            Select-Object -First 1
        if ($diagnostic) {
            $diagnostic = $diagnostic.Substring(0, [Math]::Min($diagnostic.Length, 300))
            Stop-HiveRun "Hive statement failed during $script:currentStage. $diagnostic"
        }
        Stop-HiveRun "Hive statement failed during $script:currentStage; detailed output was suppressed."
    }
}

function Invoke-HiveQuery([string]$SqlFilePath, [string]$OutputPath) {
    $queryText = [System.IO.File]::ReadAllText($SqlFilePath).Trim()
    $queryStatements = @($queryText.Split(';') | ForEach-Object { $_.Trim() } | Where-Object { $_ })
    if ($queryStatements.Count -ne 1) {
        Stop-HiveRun "A Hive validation SQL file must contain exactly one query."
    }
    $arguments = @(
        "compose", "--env-file", $environmentFile, "-f", $composeFile,
        "exec", "-e", "TERM=dumb", "-e", "JAVA_TOOL_OPTIONS=-Dorg.jline.terminal.dumb=true",
        "-T", "hiveserver2", "/opt/hive/bin/beeline",
        "-u", "jdbc:hive2://localhost:10000/default", "-n", "hive",
        "--silent=false", "--showHeader=true", "--outputformat=csv2",
        "-e", ($queryStatements[0] + ';')
    )
    $previousPreference = $ErrorActionPreference
    try {
        $ErrorActionPreference = 'Continue'
        $rows = @(& docker @arguments 2>$null)
        $exitCode = $LASTEXITCODE
    } finally {
        $ErrorActionPreference = $previousPreference
    }
    if ($exitCode -ne 0) {
        Stop-HiveRun "A Hive validation query failed; database and source details were suppressed."
    }
    [System.IO.File]::WriteAllLines(
        $OutputPath,
        [string[]]$rows,
        [System.Text.UTF8Encoding]::new($false)
    )
}

try {
    Push-Location $repoRoot

    if (-not $AttemptId) {
        $AttemptId = [datetime]::UtcNow.ToString("yyyyMMdd'T'HHmmssfff'Z'", [System.Globalization.CultureInfo]::InvariantCulture) + '-' + [guid]::NewGuid().ToString('N').Substring(0, 8)
    }
    if ($AttemptId -notmatch '^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$') {
        Stop-HiveRun "Attempt ID is invalid. Use only letters, digits, underscore, and hyphen."
    }

    $resolvedExperimentReports = Resolve-ExperimentReportInputs $ExperimentReports
    $stageDirectory = Join-Path ([System.IO.Path]::GetTempPath()) "project-health-hive-v2-$AttemptId"
    if (Test-Path -LiteralPath $stageDirectory) {
        Stop-HiveRun "The generated temporary staging path already exists; it was not modified."
    }
    $reportPath = Join-Path $repoRoot "data\reports\hive-v2\$AttemptId.json"
    if (Test-Path -LiteralPath $reportPath) {
        Stop-HiveRun "The attempt report already exists; choose a new attempt ID."
    }

    $currentStage = 'source validation and staging'
    $env:PYTHONPATH = Join-Path $repoRoot 'src'
    $prepareArgs = @(
        '-m', $pythonModule, 'prepare-v2',
        '--experiment-reports'
    )
    $prepareArgs += $resolvedExperimentReports
    $prepareArgs += @(
        '--processed-root', (Join-Path $repoRoot 'data\processed'),
        '--curated-root', (Join-Path $repoRoot 'data\curated'),
        '--staging-dir', $stageDirectory,
        '--attempt-id', $AttemptId
    )
    & python @prepareArgs
    if ($LASTEXITCODE -ne 0) {
        Stop-HiveRun "Source validation/staging failed; Docker was not started."
    }

    $hiveConfigRoot = Join-Path $stageDirectory 'hive-config'
    foreach ($serviceConfigName in @('hive-metastore', 'hiveserver2')) {
        $serviceConfigDirectory = Join-Path $hiveConfigRoot $serviceConfigName
        New-Item -ItemType Directory -Path $serviceConfigDirectory | Out-Null
        foreach ($configName in @('core-site.xml', 'hdfs-site.xml', 'hive-site.xml')) {
            Copy-Item `
                -LiteralPath (Join-Path $repoRoot "docker\hive\conf\$configName") `
                -Destination (Join-Path $serviceConfigDirectory $configName) `
                -ErrorAction Stop
        }
    }

    $currentStage = 'Docker Engine and storage preflight'
    $dockerOs = (Invoke-Docker @("info", "--format", "{{.OSType}}") | Select-Object -First 1).Trim()
    if ($dockerOs -ne 'linux') {
        Stop-HiveRun "A running Linux Docker Engine is required; no services were started."
    }
    Test-DockerDriveD $DockerDiskImageLocation
    $running = @(Invoke-Docker @("ps", "--filter", "label=com.docker.compose.project=project-health-plan33-hive", "--format", "{{.Names}}"))
    if ($running.Count -gt 0) {
        Stop-HiveRun "This isolated Hive Compose project already has running containers; stop and inspect them before retrying."
    }

    Ensure-HiveCredentials
    Ensure-PostgresDriver
    $env:HIVE_STAGE_ROOT = $stageDirectory
    $env:HIVE_CONFIG_ROOT = $hiveConfigRoot
    $null = Invoke-Compose @("config", "--quiet")

    # Fixed image tags only. This pull occurs after the explicit storage and Engine preflight.
    $currentStage = 'fixed image preparation'
    $null = Invoke-Compose @("pull")
    $started = $true
    $currentStage = 'service startup'
    $null = Invoke-Compose @("up", "-d", "--wait")

    $currentStage = 'HDFS safe-mode release'
    $null = Invoke-Compose @("exec", "-T", "hdfs-client", "hdfs", "dfsadmin", "-safemode", "leave")
    $safeModeState = (Invoke-Compose @("exec", "-T", "hdfs-client", "hdfs", "dfsadmin", "-safemode", "get") -join " ")
    if ($safeModeState -notmatch 'Safe mode is OFF') {
        Stop-HiveRun "HDFS NameNode remained in safe mode after DataNode readiness; no data was uploaded."
    }

    $hdfsBase = "$hiveRoot/attempts/$AttemptId"
    $currentStage = 'HDFS attempt-path uniqueness check'
    $probeArgs = @(
        "compose", "--env-file", $environmentFile, "-f", $composeFile,
        "exec", "-T", "hdfs-client", "hdfs", "dfs", "-test", "-e", $hdfsBase
    )
    $previousPreference = $ErrorActionPreference
    try {
        $ErrorActionPreference = 'Continue'
        $null = & docker @probeArgs 2>$null
        $probeExitCode = $LASTEXITCODE
    } finally {
        $ErrorActionPreference = $previousPreference
    }
    if ($probeExitCode -eq 0) {
        Stop-HiveRun "The HDFS attempt path already exists; no data was overwritten."
    }

    $currentStage = 'HDFS path probe and data upload'
    $stageManifest = Get-Content -LiteralPath (Join-Path $stageDirectory 'stage_manifest.json') -Raw | ConvertFrom-Json
    if ($stageManifest.schema_version -ne 2 -or $stageManifest.attempt_id -ne $AttemptId -or -not $stageManifest.experiments) {
        Stop-HiveRun "The v2 staging manifest did not match the current attempt."
    }
    $tables = @('commits', 'issues', 'pull_requests', 'contributors', 'releases', 'run_summaries', 'monthly_metrics')
    foreach ($table in $tables) {
        foreach ($experiment in @($stageManifest.experiments)) {
            $experimentId = [string]$experiment.experiment_id
            $stageKey = [string]$experiment.stage_key
            $currentStage = "HDFS upload for $table, $experimentId"
            $partition = "attempt_id=$AttemptId/experiment_id=$experimentId"
            $target = "$hdfsBase/tables/$table/$partition"
            $source = "/staging/tables/$table/experiment_key=$stageKey"
            $upload = "set -e; hdfs dfs -mkdir -p '$target'; hdfs dfs -put '$source'/*.jsonl '$target/'"
            $null = Invoke-Compose @("exec", "-T", "hdfs-client", "bash", "-lc", $upload)
        }
    }

    $currentStage = 'HDFS Hive catalog directory preparation'
    $safeModeState = (Invoke-Compose @("exec", "-T", "hdfs-client", "hdfs", "dfsadmin", "-safemode", "get") -join " ")
    if ($safeModeState -notmatch 'Safe mode is OFF') {
        $null = Invoke-Compose @("exec", "-T", "hdfs-client", "hdfs", "dfsadmin", "-safemode", "leave")
        $safeModeState = (Invoke-Compose @("exec", "-T", "hdfs-client", "hdfs", "dfsadmin", "-safemode", "get") -join " ")
    }
    if ($safeModeState -notmatch 'Safe mode is OFF') {
        Stop-HiveRun "HDFS NameNode re-entered safe mode before Hive catalog setup; no DDL was run."
    }
    foreach ($table in $tables) {
        $catalogPath = "$hiveRoot/catalog/$table"
        $null = Invoke-Compose @("exec", "-T", "hdfs-client", "hdfs", "dfs", "-mkdir", "-p", $catalogPath)
    }

    $currentStage = 'Hive table DDL execution'
    $ddlText = [System.IO.File]::ReadAllText($createTablesSql)
    $ddlStatements = @($ddlText.Split(';') | ForEach-Object { $_.Trim() } | Where-Object { $_ })
    if (
        $ddlStatements.Count -ne 8 -or
        $ddlStatements[0] -notmatch '^CREATE DATABASE IF NOT EXISTS project_health_v2\b' -or
        @($ddlStatements | Where-Object { $_ -match '^CREATE EXTERNAL TABLE IF NOT EXISTS project_health_v2\.' }).Count -ne 7 -or
        @($ddlStatements | Where-Object { $_ -match 'PARTITIONED BY \(attempt_id STRING, experiment_id STRING\)' }).Count -ne 7
    ) {
        Stop-HiveRun "Hive DDL file did not match the expected database and seven-table statement contract."
    }
    foreach ($statement in $ddlStatements) {
        Invoke-HiveStatement ($statement + ';')
    }
    $currentStage = 'Hive catalog table verification'
    $tablesOutputPath = Join-Path $stageDirectory 'tables.csv'
    Invoke-HiveQuery $verifyTablesSql $tablesOutputPath
    $expectedTables = @('commits', 'contributors', 'issues', 'monthly_metrics', 'pull_requests', 'releases', 'run_summaries')
    $actualTables = @(Import-Csv -LiteralPath $tablesOutputPath | ForEach-Object { $_.tab_name })
    $missingTables = @($expectedTables | Where-Object { $_ -notin $actualTables })
    if ($missingTables.Count -gt 0) {
        Stop-HiveRun "Hive DDL did not create the required catalog tables: $($missingTables -join ',')."
    }
    $currentStage = 'Hive partition registration'
    $stageExperimentCount = @($stageManifest.experiments).Count
    $expectedPartitionCount = 7 * $stageExperimentCount
    $partitionSql = [System.IO.File]::ReadAllText((Join-Path $stageDirectory 'register_partitions.sql'))
    $partitionStatements = @($partitionSql.Split(';') | ForEach-Object { $_.Trim() } | Where-Object { $_ })
    if (
        $partitionStatements.Count -ne $expectedPartitionCount -or
        @($partitionStatements | Where-Object { $_ -notmatch '^ALTER TABLE project_health_v2\.' }).Count -ne 0
    ) {
        Stop-HiveRun "Partition registration SQL did not match the expected seven-tables-per-experiment contract."
    }
    foreach ($statement in $partitionStatements) {
        Invoke-HiveStatement ($statement + ';')
    }

    $queryFiles = @{
        counts = 'query_counts.sql'
        summaries = 'query_summaries.sql'
        metrics = 'query_metrics.sql'
        grouped = 'query_grouped.sql'
    }
    $queryOutputs = @{}
    foreach ($name in $queryFiles.Keys) {
        $currentStage = "Hive validation query: $name"
        $sqlPath = Join-Path $stageDirectory $queryFiles[$name]
        $csvPath = Join-Path $stageDirectory "$name.csv"
        Invoke-HiveQuery $sqlPath $csvPath
        $queryOutputs[$name] = $csvPath
    }

    $currentStage = 'Python/Hive result comparison and report write'
    $verifyArgs = @(
        '-m', $pythonModule, 'verify-v2',
        '--staging-dir', $stageDirectory,
        '--counts-csv', $queryOutputs.counts,
        '--summaries-csv', $queryOutputs.summaries,
        '--metrics-csv', $queryOutputs.metrics,
        '--grouped-csv', $queryOutputs.grouped,
        '--processed-root', (Join-Path $repoRoot 'data\processed'),
        '--curated-root', (Join-Path $repoRoot 'data\curated'),
        '--report-file', $reportPath
    )
    & python @verifyArgs
    $verifyExit = $LASTEXITCODE
    if ($verifyExit -ne 0) {
        Stop-HiveRun "Hive data checks did not pass; inspect the ignored attempt report before retrying."
    }

    Write-Host "Hive v2 validation succeeded. Report created under data/reports/hive-v2/$AttemptId.json."
} catch {
    [Console]::Error.WriteLine($_.Exception.Message)
    $failureCode = 1
} finally {
    if ($started) {
        $currentStage = 'service shutdown'
        try {
            $null = Invoke-Compose @("stop")
        } catch {
            [Console]::Error.WriteLine("Could not confirm that all Hive services stopped; inspect the isolated Compose project.")
            $failureCode = 1
        }
    }
    if ($stageDirectory -and (Test-Path -LiteralPath $stageDirectory)) {
        $resolvedStage = (Resolve-Path -LiteralPath $stageDirectory).Path
        $tempRoot = [System.IO.Path]::GetFullPath([System.IO.Path]::GetTempPath())
        if ($resolvedStage.StartsWith($tempRoot, [System.StringComparison]::OrdinalIgnoreCase)) {
            Remove-Item -LiteralPath $resolvedStage -Recurse -Force
        }
    }
    if ($null -ne $previousPythonPath) { $env:PYTHONPATH = $previousPythonPath } else { Remove-Item Env:PYTHONPATH -ErrorAction SilentlyContinue }
    if ($null -ne $previousStageRoot) { $env:HIVE_STAGE_ROOT = $previousStageRoot } else { Remove-Item Env:HIVE_STAGE_ROOT -ErrorAction SilentlyContinue }
    if ($null -ne $previousConfigRoot) { $env:HIVE_CONFIG_ROOT = $previousConfigRoot } else { Remove-Item Env:HIVE_CONFIG_ROOT -ErrorAction SilentlyContinue }
    Pop-Location -ErrorAction SilentlyContinue
}

if ($failureCode -ne 0) { exit $failureCode }
