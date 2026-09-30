[CmdletBinding()]
param()

$ErrorActionPreference = "Stop"
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$frontendRoot = Join-Path $repoRoot "frontend"
$specPath = Join-Path $repoRoot "packaging\project_health_desktop.spec"
$distPath = Join-Path $repoRoot "dist\windows"
$workPath = Join-Path $repoRoot "build\pyinstaller"
$previousApiBaseUrl = [Environment]::GetEnvironmentVariable("VITE_API_BASE_URL", "Process")

if ([System.Environment]::OSVersion.Platform -ne [System.PlatformID]::Win32NT) {
    throw "The desktop package can only be built on Windows."
}

if (-not (Test-Path -LiteralPath (Join-Path $frontendRoot "package-lock.json") -PathType Leaf)) {
    throw "frontend/package-lock.json is missing."
}

try {
    # Desktop and single-port app builds must use the page's same-origin API.
    [Environment]::SetEnvironmentVariable("VITE_API_BASE_URL", "", "Process")
    Push-Location $frontendRoot
    try {
        & npm run build
        if ($LASTEXITCODE -ne 0) {
            throw "The frontend production build failed."
        }
    }
    finally {
        Pop-Location
    }

    & python -m PyInstaller `
        --clean `
        --noconfirm `
        --distpath $distPath `
        --workpath $workPath `
        $specPath
    if ($LASTEXITCODE -ne 0) {
        throw "The Windows desktop package build failed."
    }
}
finally {
    [Environment]::SetEnvironmentVariable(
        "VITE_API_BASE_URL",
        $previousApiBaseUrl,
        "Process"
    )
}

$artifact = Join-Path $distPath "ProjectHealthStudio.exe"
if (-not (Test-Path -LiteralPath $artifact -PathType Leaf)) {
    throw "The expected desktop executable was not created."
}

Write-Host "Desktop artifact: $artifact"
