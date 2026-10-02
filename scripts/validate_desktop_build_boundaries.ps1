[CmdletBinding()]
param()

$ErrorActionPreference = "Stop"
$buildScript = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot "build_desktop.ps1")).Path
$tokens = $null
$parseErrors = $null
[System.Management.Automation.Language.Parser]::ParseFile(
    $buildScript,
    [ref]$tokens,
    [ref]$parseErrors
) | Out-Null
if ($parseErrors.Count -gt 0) {
    throw "build_desktop.ps1 has PowerShell syntax errors."
}

$tempRoot = [IO.Path]::GetFullPath([IO.Path]::GetTempPath()).TrimEnd('\', '/')
$fixtureRoot = Join-Path $tempRoot "ProjectHealthStudio-plan60-$([guid]::NewGuid().ToString('N'))"
$fixtureScript = Join-Path $fixtureRoot "scripts\build_desktop.ps1"
New-Item -ItemType Directory -Path (Split-Path -Parent $fixtureScript) | Out-Null
New-Item -ItemType Directory -Path (Join-Path $fixtureRoot "src\project_health") | Out-Null
New-Item -ItemType Directory -Path (Join-Path $fixtureRoot "frontend") | Out-Null
Copy-Item -LiteralPath $buildScript -Destination $fixtureScript
Set-Content -LiteralPath (Join-Path $fixtureRoot "src\project_health\__init__.py") -Value '__version__ = "0.2.0"' -Encoding UTF8
Set-Content -LiteralPath (Join-Path $fixtureRoot "frontend\package-lock.json") -Value '{}' -Encoding UTF8
Set-Content -LiteralPath (Join-Path $fixtureRoot ".gitignore") -Value @("dist/", "build/") -Encoding ASCII

# The build script now checks Git before allocating output parents or resolving
# child paths. Give this isolated fixture a clean synthetic source identity.
& git -C $fixtureRoot init -q
if ($LASTEXITCODE -ne 0) { throw "Unable to initialize the isolated Git fixture." }
& git -C $fixtureRoot config user.name "Packaging Fixture"
if ($LASTEXITCODE -ne 0) { throw "Unable to configure the isolated Git fixture." }
& git -C $fixtureRoot config user.email "fixture@example.invalid"
if ($LASTEXITCODE -ne 0) { throw "Unable to configure the isolated Git fixture." }
& git -C $fixtureRoot add .
if ($LASTEXITCODE -ne 0) { throw "Unable to stage the isolated Git fixture." }
& git -C $fixtureRoot commit -q -m "fixture source"
if ($LASTEXITCODE -ne 0) { throw "Unable to commit the isolated Git fixture." }

try {
    # The first call starts with no dist/build parents and intentionally fails
    # on an escaping output path before npm or PyInstaller can run.
    $boundaryMessage = $null
    try {
        & $fixtureScript -OutputDirectory "outside\escape" -WorkDirectory "build\new-work"
    }
    catch {
        $boundaryMessage = $_.Exception.Message
    }
    if (-not $boundaryMessage -or $boundaryMessage -notmatch "direct child") {
        throw "The build script did not reject an output path outside dist."
    }
    if (-not (Test-Path -LiteralPath (Join-Path $fixtureRoot "dist") -PathType Container)) {
        throw "The script did not create the missing dist parent."
    }
    if (-not (Test-Path -LiteralPath (Join-Path $fixtureRoot "build") -PathType Container)) {
        throw "The script did not create the missing build parent."
    }

    # An existing output directory must fail before any build and retain its
    # sentinel unchanged.
    $existingOutput = Join-Path $fixtureRoot "dist\keep-output"
    New-Item -ItemType Directory -Path $existingOutput | Out-Null
    $sentinel = Join-Path $existingOutput "preserve.txt"
    Set-Content -LiteralPath $sentinel -Value "preserve-existing-output" -Encoding UTF8
    $existingMessage = $null
    try {
        & $fixtureScript -OutputDirectory "dist\keep-output" -WorkDirectory "build\new-work"
    }
    catch {
        $existingMessage = $_.Exception.Message
    }
    if (-not $existingMessage -or $existingMessage -notmatch "already exists") {
        throw "The build script did not reject an existing output directory."
    }
    if ((Get-Content -LiteralPath $sentinel -Raw).Trim() -ne "preserve-existing-output") {
        throw "The existing output sentinel changed."
    }
    if (Test-Path -LiteralPath (Join-Path $fixtureRoot "build\new-work")) {
        throw "The build script created work output before rejecting the existing destination."
    }

    # Native stderr becomes a terminating NativeCommandError in Windows
    # PowerShell 5.1 with ErrorActionPreference=Stop. Verify the builder's
    # temporary Continue preference still logs both streams and preserves exit
    # codes zero and seven under each installed Windows PowerShell engine.
    $pythonCommand = Get-Command python.exe -ErrorAction Stop
    $syntheticPython = Join-Path $fixtureRoot "synthetic_stderr.py"
    $captureScript = Join-Path $fixtureRoot "capture_native_output.ps1"
    Set-Content -LiteralPath $syntheticPython -Encoding ASCII -Value @'
import sys
print('SYNTHETIC_STDOUT', flush=True)
print('SYNTHETIC_STDERR', file=sys.stderr, flush=True)
sys.exit(int(sys.argv[1]))
'@
    Set-Content -LiteralPath $captureScript -Encoding UTF8 -Value @'
param([string]$PythonPath, [string]$ChildPath, [int]$ExpectedExit, [string]$LogPath)
$ErrorActionPreference = 'Stop'
$previousPreference = $ErrorActionPreference
try {
    $ErrorActionPreference = 'Continue'
    & $PythonPath $ChildPath $ExpectedExit 2>&1 | Tee-Object -FilePath $LogPath -ErrorAction Stop
    $capturedExit = $LASTEXITCODE
}
finally {
    $ErrorActionPreference = $previousPreference
}
$log = Get-Content -LiteralPath $LogPath -Raw
$hasStdout = $log.Contains('SYNTHETIC_STDOUT')
$hasStderr = $log.Contains('SYNTHETIC_STDERR')
if ($ErrorActionPreference -ne 'Stop' -or $capturedExit -ne $ExpectedExit -or -not $hasStdout -or -not $hasStderr) {
    exit 9
}
exit 0
'@
    $shellPaths = @()
    foreach ($shellName in @("powershell.exe", "pwsh.exe")) {
        $shell = Get-Command $shellName -ErrorAction SilentlyContinue
        if ($shell -and $shellPaths -notcontains $shell.Source) {
            $shellPaths += $shell.Source
        }
    }
    foreach ($shellPath in $shellPaths) {
        foreach ($expectedExit in @(0, 7)) {
            $logPath = Join-Path $fixtureRoot (
                "native-log-$([IO.Path]::GetFileNameWithoutExtension($shellPath))-$expectedExit.txt"
            )
            $previousPreference = $ErrorActionPreference
            try {
                # Windows PowerShell 5.1 may turn stderr emitted by the child
                # PowerShell process into a terminating NativeCommandError.
                $ErrorActionPreference = "Continue"
                & $shellPath -NoLogo -NoProfile -ExecutionPolicy Bypass `
                    -File $captureScript $pythonCommand.Source $syntheticPython $expectedExit $logPath 2>&1 | Out-Null
                $shellExitCode = $LASTEXITCODE
            }
            finally {
                $ErrorActionPreference = $previousPreference
            }
            if ($shellExitCode -ne 0) {
                throw "Native stderr or exit-code capture failed under $shellPath for exit $expectedExit."
            }
        }
    }
    if ($shellPaths.Count -eq 0) {
        throw "No supported PowerShell executable was found for native logging validation."
    }

    Write-Host "Desktop build boundary checks passed in an isolated temporary fixture."
    Write-Host "Native stdout/stderr and exit-code logging passed under $($shellPaths.Count) PowerShell engine(s)."
}
finally {
    $resolvedFixture = [IO.Path]::GetFullPath($fixtureRoot)
    $resolvedParent = [IO.Path]::GetDirectoryName($resolvedFixture).TrimEnd('\', '/')
    if (
        [string]::Equals($resolvedParent, $tempRoot, [StringComparison]::OrdinalIgnoreCase) -and
        [IO.Path]::GetFileName($resolvedFixture).StartsWith(
            "ProjectHealthStudio-plan60-",
            [StringComparison]::Ordinal
        )
    ) {
        Remove-Item -LiteralPath $resolvedFixture -Recurse -Force
    }
    else {
        throw "Refusing to remove a temporary fixture outside its generated temp directory."
    }
}
