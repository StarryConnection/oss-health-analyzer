<#
.SYNOPSIS
Starts the existing local Hive stack and its fixed-query gateway without pulling images or formatting HDFS.

.PARAMETER DockerDiskImageLocation
Optional confirmed Docker Desktop data directory; it must be on D:.
#>
[CmdletBinding()]
param([string]$DockerDiskImageLocation)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$composeBase = Join-Path $repoRoot 'docker-compose.hive.yml'
$composeOverlay = Join-Path $repoRoot 'docker-compose.hive-query.yml'
$envFile = Join-Path $repoRoot 'docker\hive\.env'
$jdbcJar = Join-Path $repoRoot 'docker\hive\lib\postgresql-42.7.5.jar'
$configSource = Join-Path $repoRoot 'docker\hive\conf'
$configRoot = Join-Path $repoRoot 'docker\hive\query-gateway\tmp\config'
$projectName = 'project-health-plan33-hive'
$networkName = 'project-health-plan33-hive_hive_isolated'
$namenodeVolume = 'project-health-plan33-hive-namenode-data'
$requiredVolumes = @(
    'project-health-plan33-hive-postgres-data',
    $namenodeVolume,
    'project-health-plan33-hive-datanode-data'
)
$previousConfigRoot = $env:HIVE_CONFIG_ROOT
$previousStageRoot = $env:HIVE_STAGE_ROOT
$previousErrorActionPreference = $ErrorActionPreference
$composeArgs = @()
$startupAttempted = $false

function Stop-QueryStart([string]$Message) { throw $Message }

function Invoke-Docker([string[]]$Arguments) {
    try {
        $output = @(& docker @Arguments 2>$null)
        $code = $LASTEXITCODE
    } catch {
        Stop-QueryStart 'The local Docker command could not be completed.'
    }
    if ($code -ne 0) { Stop-QueryStart 'A local Docker preflight or startup command failed.' }
    return $output
}

function Test-DockerDriveD([string]$ConfirmedLocation) {
    $registryRoot = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Lxss'
    $registryLocations = [System.Collections.Generic.List[string]]::new()
    $settingsLocations = [System.Collections.Generic.List[string]]::new()
    if (Test-Path -LiteralPath $registryRoot) {
        foreach ($key in (Get-ChildItem -LiteralPath $registryRoot -ErrorAction SilentlyContinue)) {
            $entry = Get-ItemProperty -LiteralPath $key.PSPath -ErrorAction SilentlyContinue
            if (-not $entry) { continue }
            $distribution = $entry.PSObject.Properties['DistributionName']
            $basePath = $entry.PSObject.Properties['BasePath']
            if ($distribution -and $distribution.Value -match '(?i)dockerdesktopwsl|docker-desktop-data' -and
                $basePath -and $basePath.Value -is [string]) {
                $registryLocations.Add($basePath.Value)
            }
        }
    }
    $settingsCandidates = @(
        (Join-Path $env:APPDATA 'Docker\settings-store.json'),
        (Join-Path $env:APPDATA 'Docker\settings.json'),
        (Join-Path $env:LOCALAPPDATA 'Docker\settings-store.json')
    )
    foreach ($settingsPath in $settingsCandidates) {
        if (Test-Path -LiteralPath $settingsPath -PathType Leaf) {
            try {
                $text = [System.IO.File]::ReadAllText($settingsPath)
                foreach ($match in [regex]::Matches($text, '"(?:diskImageLocation|diskImagePath)"\s*:\s*"([^"]+)"')) {
                    $settingsLocations.Add($match.Groups[1].Value.Replace('\\', '\'))
                }
            } catch { }
        }
    }
    $locations = if ($ConfirmedLocation) { @($ConfirmedLocation) }
        elseif ($settingsLocations.Count) { @($settingsLocations) }
        else { @($registryLocations) }
    $locations = @($locations | Where-Object { $_ } | Select-Object -Unique)
    if (-not $locations.Count) { Stop-QueryStart 'Docker Desktop data location is unverified; startup was refused.' }
    foreach ($location in $locations) {
        if ($location -notmatch '(?i)^D:\\' -or -not (Test-Path -LiteralPath $location)) {
            Stop-QueryStart 'Docker Desktop data must be available on D:; startup was refused.'
        }
    }
    if ([System.IO.DriveInfo]::new('D:\').AvailableFreeSpace -lt 12GB) {
        Stop-QueryStart 'D: has less than 12 GB free; startup was refused.'
    }
}

function Test-PostgresDriver([string]$Path) {
    try {
        Add-Type -AssemblyName System.IO.Compression.FileSystem
        $archive = [System.IO.Compression.ZipFile]::OpenRead($Path)
        try { return $null -ne $archive.GetEntry('org/postgresql/Driver.class') }
        finally { $archive.Dispose() }
    } catch { return $false }
}

function Test-NoReparsePath([string]$Path) {
    $candidate = [System.IO.Path]::GetFullPath($Path)
    while ($candidate.StartsWith($repoRoot, [System.StringComparison]::OrdinalIgnoreCase)) {
        if (Test-Path -LiteralPath $candidate) {
            $item = Get-Item -LiteralPath $candidate -Force
            if ($item.Attributes -band [System.IO.FileAttributes]::ReparsePoint) {
                Stop-QueryStart 'The ignored runtime-config path contains a reparse point; no files were copied.'
            }
        }
        if ($candidate.TrimEnd('\') -eq $repoRoot.TrimEnd('\')) { break }
        $candidate = Split-Path -Parent $candidate
    }
}

function Prepare-ConfigCopies {
    $ignoreRule = [System.IO.File]::ReadAllLines((Join-Path $repoRoot '.gitignore')) |
        Where-Object { $_.Trim() -eq 'tmp/' }
    if (-not $ignoreRule) { Stop-QueryStart 'The runtime config location is not confirmed ignored; no config files were copied.' }
    Test-NoReparsePath $configRoot
    $names = @('core-site.xml', 'hdfs-site.xml', 'hive-site.xml')
    foreach ($service in @('hive-metastore', 'hiveserver2')) {
        $sourceDirectory = Join-Path $configSource $service
        $destinationDirectory = Join-Path $configRoot $service
        Test-NoReparsePath $destinationDirectory
        New-Item -ItemType Directory -Path $destinationDirectory -Force | Out-Null
        $extras = @(Get-ChildItem -LiteralPath $destinationDirectory -Force | Where-Object { $_.Name -notin $names })
        if ($extras.Count) { Stop-QueryStart 'Runtime config directory contains unexpected files; it was left unchanged.' }
        foreach ($name in $names) {
            $source = Join-Path $configSource $name
            $destination = Join-Path $destinationDirectory $name
            if (-not (Test-Path -LiteralPath $source -PathType Leaf)) {
                Stop-QueryStart "Required Hive config file is missing: $name."
            }
            if (Test-Path -LiteralPath $destination -PathType Leaf) {
                if ((Get-FileHash -LiteralPath $source -Algorithm SHA256).Hash -ne
                    (Get-FileHash -LiteralPath $destination -Algorithm SHA256).Hash) {
                    Stop-QueryStart 'An existing runtime config copy differs from source; it was not overwritten.'
                }
            } else {
                Copy-Item -LiteralPath $source -Destination $destination
            }
        }
    }
}

try {
    Push-Location $repoRoot
    foreach ($path in @($composeBase, $composeOverlay, $envFile, $jdbcJar)) {
        if (-not (Test-Path -LiteralPath $path -PathType Leaf)) {
            Stop-QueryStart "Required local Hive runtime file is missing: $([System.IO.Path]::GetFileName($path))."
        }
    }
    $envValues = @{}
    foreach ($line in [System.IO.File]::ReadAllLines($envFile)) {
        if ($line -match '^\s*([A-Z_]+)=(.*)$') { $envValues[$Matches[1]] = $Matches[2] }
    }
    if ($envValues.POSTGRES_DB -ne 'metastore_db' -or $envValues.POSTGRES_USER -ne 'hive' -or
        $envValues.POSTGRES_PASSWORD -notmatch '^[0-9a-f]{64}$') {
        Stop-QueryStart 'Existing docker/hive/.env credentials are missing or invalid; they were not changed.'
    }
    if (-not (Test-PostgresDriver $jdbcJar)) { Stop-QueryStart 'The existing PostgreSQL JDBC JAR is invalid; it was not changed.' }

    Test-DockerDriveD $DockerDiskImageLocation
    if ((Invoke-Docker @('info', '--format', '{{.OSType}}') | Select-Object -First 1).Trim() -ne 'linux') {
        Stop-QueryStart 'A local Linux Docker Engine is required; startup was refused.'
    }
    foreach ($image in @('apache/hadoop:3.4.1', 'apache/hive:4.2.1', 'postgres:17.11-bookworm')) {
        if (-not (Invoke-Docker @('image', 'inspect', '--format', '{{.Id}}', $image))) {
            Stop-QueryStart "Required image is not already local: $image. Images will not be pulled."
        }
    }
    foreach ($volume in $requiredVolumes) {
        if (-not (Invoke-Docker @('volume', 'inspect', '--format', '{{.Name}}', $volume))) {
            Stop-QueryStart "Required existing named volume is missing: $volume. No volume will be created."
        }
    }
    $networkInternal = (Invoke-Docker @(
        'network', 'inspect', '--format', '{{.Internal}}', $networkName
    ) | Select-Object -First 1).Trim()
    if ($networkInternal -ne 'true') {
        Stop-QueryStart 'The existing Hive network is missing or is not internal; startup was refused.'
    }
    $null = Invoke-Docker @(
        'run', '--rm', '--pull=never', '--network', 'none', '--read-only',
        '--mount', "type=volume,source=$namenodeVolume,target=/data,readonly",
        '--entrypoint', 'bash', 'apache/hadoop:3.4.1', '-lc',
        'test -s /data/dfs/name/current/VERSION'
    )

    Prepare-ConfigCopies
    $env:HIVE_CONFIG_ROOT = $configRoot
    $env:HIVE_STAGE_ROOT = Join-Path $repoRoot 'docker\hive'
    $composeArgs = @(
        'compose', '--project-name', $projectName,
        '--env-file', $envFile, '--file', $composeBase, '--file', $composeOverlay
    )
    $null = Invoke-Docker ($composeArgs + @('config', '--quiet'))
    $startupAttempted = $true
    $null = Invoke-Docker ($composeArgs + @('up', '--detach', '--pull', 'never', '--wait'))
    Write-Host 'Hive query stack and gateway are running. No images were pulled and named volumes were preserved.'
} catch {
    if ($startupAttempted -and $composeArgs.Count -gt 0) {
        try {
            $null = Invoke-Docker ($composeArgs + @('stop'))
        } catch { }
    }
    [Console]::Error.WriteLine("Hive query stack was not started: $($_.Exception.Message)")
    exit 1
} finally {
    if ($null -ne $previousConfigRoot) { $env:HIVE_CONFIG_ROOT = $previousConfigRoot }
    else { Remove-Item Env:HIVE_CONFIG_ROOT -ErrorAction SilentlyContinue }
    if ($null -ne $previousStageRoot) { $env:HIVE_STAGE_ROOT = $previousStageRoot }
    else { Remove-Item Env:HIVE_STAGE_ROOT -ErrorAction SilentlyContinue }
    Pop-Location -ErrorAction SilentlyContinue
    $ErrorActionPreference = $previousErrorActionPreference
}
