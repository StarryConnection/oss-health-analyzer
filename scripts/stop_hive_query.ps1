<#
.SYNOPSIS
Stops the local Hive query stack and preserves all existing Hive data volumes.
#>
[CmdletBinding()]
param()

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$composeBase = Join-Path $repoRoot 'docker-compose.hive.yml'
$composeOverlay = Join-Path $repoRoot 'docker-compose.hive-query.yml'
$envFile = Join-Path $repoRoot 'docker\hive\.env'
$configRoot = Join-Path $repoRoot 'docker\hive\query-gateway\tmp\config'
$projectName = 'project-health-plan33-hive'
$previousConfigRoot = $env:HIVE_CONFIG_ROOT
$previousStageRoot = $env:HIVE_STAGE_ROOT

if (
    -not (Test-Path -LiteralPath $composeBase -PathType Leaf) -or
    -not (Test-Path -LiteralPath $composeOverlay -PathType Leaf) -or
    -not (Test-Path -LiteralPath $envFile -PathType Leaf) -or
    -not (Test-Path -LiteralPath $configRoot -PathType Container)
) {
    [Console]::Error.WriteLine('Hive query stack configuration is missing; no service was changed.')
    exit 1
}

$env:HIVE_CONFIG_ROOT = $configRoot
$env:HIVE_STAGE_ROOT = Join-Path $repoRoot 'docker\hive'
$composeArguments = @(
    'compose', '--project-name', $projectName,
    '--env-file', $envFile, '--file', $composeBase, '--file', $composeOverlay,
    'stop'
)
try {
    $previousPreference = $ErrorActionPreference
    try {
        $ErrorActionPreference = 'Continue'
        $null = & docker @composeArguments 2>$null
        $exitCode = $LASTEXITCODE
    } finally {
        $ErrorActionPreference = $previousPreference
    }
    if ($exitCode -ne 0) {
        [Console]::Error.WriteLine('The Hive query stack could not be stopped; named volumes were not changed.')
        exit 1
    }
} finally {
    if ($null -ne $previousConfigRoot) { $env:HIVE_CONFIG_ROOT = $previousConfigRoot }
    else { Remove-Item Env:HIVE_CONFIG_ROOT -ErrorAction SilentlyContinue }
    if ($null -ne $previousStageRoot) { $env:HIVE_STAGE_ROOT = $previousStageRoot }
    else { Remove-Item Env:HIVE_STAGE_ROOT -ErrorAction SilentlyContinue }
}
Write-Host 'Hive query stack stopped. Existing Hive data volumes were preserved.'
