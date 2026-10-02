[CmdletBinding()]
param(
    [string]$OutputDirectory = "dist/windows-plan61-20261002",
    [string]$WorkDirectory = "build/pyinstaller-plan61-20261002"
)

# Supported on Windows PowerShell 5.1 and PowerShell 7.
$ErrorActionPreference = "Stop"
$minimumPowerShellVersion = [version]"5.1"
if ($PSVersionTable.PSVersion -lt $minimumPowerShellVersion) {
    throw "Desktop packaging requires Windows PowerShell 5.1 or PowerShell 7."
}
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$frontendRoot = Join-Path $repoRoot "frontend"
$specPath = Join-Path $repoRoot "packaging\project_health_desktop.spec"
$distRoot = Join-Path $repoRoot "dist"
$buildRoot = Join-Path $repoRoot "build"
$versionSource = Get-Content -LiteralPath (Join-Path $repoRoot "src\project_health\__init__.py") -Raw
$versionMatch = [regex]::Match($versionSource, '__version__\s*=\s*"([0-9]+\.[0-9]+\.[0-9]+)"')

if ([System.Environment]::OSVersion.Platform -ne [System.PlatformID]::Win32NT) {
    throw "The desktop package can only be built on Windows."
}
if (-not $versionMatch.Success) {
    throw "The product version is missing from src/project_health/__init__.py."
}
if (-not (Test-Path -LiteralPath (Join-Path $frontendRoot "package-lock.json") -PathType Leaf)) {
    throw "frontend/package-lock.json is missing."
}

$sourceCommit = (& git -C $repoRoot rev-parse HEAD).Trim()
if ($LASTEXITCODE -ne 0 -or $sourceCommit -notmatch '^[0-9a-f]{40,64}$') {
    throw "Unable to identify the source commit; desktop packaging stopped."
}
$sourceStatus = @(& git -C $repoRoot status --porcelain=v1 --untracked-files=all)
if ($LASTEXITCODE -ne 0) {
    throw "Unable to determine whether the source tree is dirty; desktop packaging stopped."
}
$sourceStatusText = $sourceStatus -join "`n"
if ($sourceStatus.Count -gt 0) {
    throw "Desktop packaging requires a clean Git working tree. Commit your changes or retry from a new clean checkout."
}
$sourceDirty = $false

# Fresh checkouts may have no ignored output parents yet. Create only these two
# named parents, then reject links before resolving any requested child path.
foreach ($parent in @($distRoot, $buildRoot)) {
    if (-not (Test-Path -LiteralPath $parent -PathType Container)) {
        New-Item -ItemType Directory -Path $parent | Out-Null
    }
    $parentItem = Get-Item -LiteralPath $parent -Force
    if (($parentItem.Attributes -band [IO.FileAttributes]::ReparsePoint) -ne 0) {
        throw "Build output parent is a link or junction; packaging stopped."
    }
}
$distRoot = (Resolve-Path -LiteralPath $distRoot).Path
$buildRoot = (Resolve-Path -LiteralPath $buildRoot).Path

function Resolve-NewChildPath([string]$Requested, [string]$Parent, [string]$Label) {
    $candidate = if ([IO.Path]::IsPathRooted($Requested)) {
        [IO.Path]::GetFullPath($Requested)
    }
    else {
        [IO.Path]::GetFullPath((Join-Path $repoRoot $Requested))
    }
    $resolvedParent = (Resolve-Path -LiteralPath $Parent).Path.TrimEnd('\', '/')
    if (-not [string]::Equals(
        [IO.Path]::GetDirectoryName($candidate).TrimEnd('\', '/'),
        $resolvedParent,
        [StringComparison]::OrdinalIgnoreCase
    )) {
        throw "$Label must be a new direct child of $resolvedParent."
    }
    if (Test-Path -LiteralPath $candidate) {
        throw "$Label already exists; choose a new, independent directory."
    }
    return $candidate
}

function Write-BuildSummary([string]$Path, [System.Collections.IDictionary]$Summary) {
    $Summary | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath $Path -Encoding UTF8
}

$distPath = Resolve-NewChildPath $OutputDirectory $distRoot "Output directory"
$workPath = Resolve-NewChildPath $WorkDirectory $buildRoot "Work directory"
$frontendDist = Join-Path $workPath "frontend-dist"
$pyinstallerWorkPath = Join-Path $workPath "pyinstaller"
$pyinstallerConfigPath = Join-Path $workPath "pyinstaller-config"
$artifact = Join-Path $distPath "ProjectHealthStudio.exe"
$manifestPath = Join-Path $distPath "ProjectHealthStudio.build-info.json"
$summaryPath = Join-Path $workPath "build-summary.json"
$npmLog = Join-Path $workPath "npm-build.log"
$pyinstallerLog = Join-Path $workPath "pyinstaller-build.log"

$buildId = "plan61-$([DateTime]::UtcNow.ToString('yyyyMMddTHHmmssZ'))-$([guid]::NewGuid().ToString('N').Substring(0, 8))"

$previousViteVariables = @{}
foreach ($item in (Get-ChildItem Env: | Where-Object { $_.Name.StartsWith("VITE_", [StringComparison]::OrdinalIgnoreCase) })) {
    $previousViteVariables[$item.Name] = $item.Value
}
$previousFrontendDist = [Environment]::GetEnvironmentVariable("PROJECT_HEALTH_FRONTEND_DIST", "Process")
$previousPyInstallerConfig = [Environment]::GetEnvironmentVariable("PYINSTALLER_CONFIG_DIR", "Process")
$npmExitCode = $null
$pyinstallerExitCode = $null
$syntheticMarkerAbsent = $null
$buildFailure = $null
$pyinstallerWarningFiles = @()
$pyinstallerWarnings = @()
$expectedMissingImports = @("pycparser.lextab", "pycparser.yacctab", "tzdata")
$missingHiddenImports = @()
$identityManifestWritten = $false
$artifactSha256 = $null

New-Item -ItemType Directory -Path $distPath | Out-Null
New-Item -ItemType Directory -Path $workPath | Out-Null
New-Item -ItemType Directory -Path $frontendDist, $pyinstallerWorkPath, $pyinstallerConfigPath | Out-Null

try {
    # Use a same-origin production bundle and keep Vite/PyInstaller state inside
    # this fresh work directory. A synthetic marker verifies VITE_* isolation.
    [Environment]::SetEnvironmentVariable(
        "VITE_PLAN60_SANITIZER_TEST",
        "plan60-synthetic-secret-$buildId",
        "Process"
    )
    foreach ($name in @([Environment]::GetEnvironmentVariables("Process").Keys)) {
        if ([string]$name -like "VITE_*") {
            [Environment]::SetEnvironmentVariable([string]$name, $null, "Process")
        }
    }
    [Environment]::SetEnvironmentVariable("VITE_API_BASE_URL", "", "Process")
    [Environment]::SetEnvironmentVariable("PROJECT_HEALTH_FRONTEND_DIST", $frontendDist, "Process")
    [Environment]::SetEnvironmentVariable("PYINSTALLER_CONFIG_DIR", $pyinstallerConfigPath, "Process")

    Push-Location $frontendRoot
    try {
        $previousNativeCommandPreference = $ErrorActionPreference
        try {
            # Windows PowerShell 5.1 turns native stderr into a terminating
            # NativeCommandError when the preference is Stop. Keep streams
            # logged while capturing the native process's real exit code.
            $ErrorActionPreference = "Continue"
            & npm run build -- --outDir $frontendDist 2>&1 | Tee-Object -FilePath $npmLog -ErrorAction Stop
            $npmExitCode = $LASTEXITCODE
        }
        finally {
            $ErrorActionPreference = $previousNativeCommandPreference
        }
        if ($npmExitCode -ne 0) {
            throw "The frontend production build failed with exit code $npmExitCode."
        }
    }
    finally {
        Pop-Location
    }

    $syntheticMarker = "plan60-synthetic-secret-$buildId"
    $markerFound = $false
    foreach ($file in (Get-ChildItem -LiteralPath $frontendDist -File -Recurse)) {
        try {
            if ([IO.File]::ReadAllText($file.FullName).Contains($syntheticMarker)) {
                $markerFound = $true
                break
            }
        }
        catch [IO.IOException] {
            # Binary assets are not text bundles and cannot contain an injected
            # JavaScript environment value in a readable form.
        }
    }
    $syntheticMarkerAbsent = -not $markerFound
    if ($markerFound) {
        throw "The synthetic VITE_* marker reached the production frontend bundle."
    }

    $previousNativeCommandPreference = $ErrorActionPreference
    try {
        $ErrorActionPreference = "Continue"
        & python -m PyInstaller `
            --clean `
            --noconfirm `
            --distpath $distPath `
            --workpath $pyinstallerWorkPath `
            $specPath 2>&1 | Tee-Object -FilePath $pyinstallerLog -ErrorAction Stop
        $pyinstallerExitCode = $LASTEXITCODE
    }
    finally {
        $ErrorActionPreference = $previousNativeCommandPreference
    }
    if ($pyinstallerExitCode -ne 0) {
        throw "The Windows desktop package build failed with exit code $pyinstallerExitCode."
    }
}
catch {
    $buildFailure = $_.Exception.Message
}
finally {
    foreach ($name in @([Environment]::GetEnvironmentVariables("Process").Keys)) {
        if ([string]$name -like "VITE_*") {
            [Environment]::SetEnvironmentVariable([string]$name, $null, "Process")
        }
    }
    foreach ($entry in $previousViteVariables.GetEnumerator()) {
        [Environment]::SetEnvironmentVariable($entry.Key, $entry.Value, "Process")
    }
    [Environment]::SetEnvironmentVariable(
        "PROJECT_HEALTH_FRONTEND_DIST",
        $previousFrontendDist,
        "Process"
    )
    [Environment]::SetEnvironmentVariable(
        "PYINSTALLER_CONFIG_DIR",
        $previousPyInstallerConfig,
        "Process"
    )

    $warningFiles = @(Get-ChildItem -LiteralPath $pyinstallerWorkPath -Filter "warn-*.txt" -File -Recurse -ErrorAction SilentlyContinue)
    $pyinstallerWarningFiles = @($warningFiles | ForEach-Object { $_.Name })
    foreach ($warningFile in $warningFiles) {
        foreach ($line in (Get-Content -LiteralPath $warningFile.FullName -ErrorAction SilentlyContinue)) {
            if (-not [string]::IsNullOrWhiteSpace($line)) {
                $pyinstallerWarnings += "$($warningFile.Name): $($line.Trim())"
            }
        }
    }
    foreach ($moduleName in $expectedMissingImports) {
        if (($pyinstallerWarnings -join "`n") -match [regex]::Escape($moduleName)) {
            $missingHiddenImports += $moduleName
        }
    }

    $summary = [ordered]@{
        schema_version = 1
        product_version = $versionMatch.Groups[1].Value
        source_commit = $sourceCommit
        source_dirty = $sourceDirty
        build_id = $buildId
        npm_exit_code = $npmExitCode
        pyinstaller_exit_code = $pyinstallerExitCode
        synthetic_vite_marker_absent = $syntheticMarkerAbsent
        pyinstaller_warning_files_available = ($pyinstallerWarningFiles.Count -gt 0)
        pyinstaller_warning_files = $pyinstallerWarningFiles
        pyinstaller_warnings = @($pyinstallerWarnings)
        missing_hidden_imports = @($missingHiddenImports)
        identity_manifest_written = $identityManifestWritten
        artifact_sha256 = $artifactSha256
        failure = $buildFailure
    }
    Write-BuildSummary $summaryPath $summary
}

if ($buildFailure) {
    throw "Desktop packaging failed: $buildFailure See $summaryPath for build results."
}
if (-not (Test-Path -LiteralPath $artifact -PathType Leaf)) {
    $summary.failure = "The expected desktop executable was not created."
    Write-BuildSummary $summaryPath $summary
    throw "The expected desktop executable was not created."
}

$sourceCommitAfter = (& git -C $repoRoot rev-parse HEAD).Trim()
$sourceStatusAfter = @(& git -C $repoRoot status --porcelain=v1 --untracked-files=all)
if ($LASTEXITCODE -ne 0) {
    $summary.failure = "Unable to verify source state after packaging."
    Write-BuildSummary $summaryPath $summary
    throw "Unable to verify source state after packaging; the artifact has no identity manifest."
}
if (
    $sourceCommitAfter -ne $sourceCommit -or
    ($sourceStatusAfter -join "`n") -cne $sourceStatusText
) {
    $summary.failure = "Source changed during packaging."
    Write-BuildSummary $summaryPath $summary
    throw "Source changed during packaging; the artifact has no identity manifest."
}

$artifactSha256 = (Get-FileHash -LiteralPath $artifact -Algorithm SHA256).Hash.ToLowerInvariant()
$manifest = [ordered]@{
    product_version = $versionMatch.Groups[1].Value
    source_commit = $sourceCommit
    source_dirty = $sourceDirty
    build_id = $buildId
    artifact_sha256 = $artifactSha256
    npm_exit_code = $npmExitCode
    pyinstaller_exit_code = $pyinstallerExitCode
    synthetic_vite_marker_absent = $syntheticMarkerAbsent
    pyinstaller_warning_files_available = ($pyinstallerWarningFiles.Count -gt 0)
    pyinstaller_warning_count = $pyinstallerWarnings.Count
    missing_hidden_imports = @($missingHiddenImports)
}
$manifest | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath $manifestPath -Encoding UTF8
$identityManifestWritten = $true
$summary.identity_manifest_written = $identityManifestWritten
$summary.artifact_sha256 = $artifactSha256
Write-BuildSummary $summaryPath $summary

Write-Host "Desktop artifact: $artifact"
Write-Host "Build identity: $buildId (dirty=$sourceDirty, sha256=$artifactSha256)"
Write-Host "Build summary: $summaryPath"
