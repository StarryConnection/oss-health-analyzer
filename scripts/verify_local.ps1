[CmdletBinding()]
param(
    [string[]]$Stage,
    [string]$EvidenceName
)

function Get-ProcessEnvironmentSnapshot {
    $snapshot = @{}
    foreach ($entry in [Environment]::GetEnvironmentVariables('Process').GetEnumerator()) {
        $snapshot[[string]$entry.Key] = [string]$entry.Value
    }
    return $snapshot
}

function Restore-ProcessEnvironmentSnapshot([System.Collections.IDictionary]$Snapshot) {
    $current = [Environment]::GetEnvironmentVariables('Process')
    $currentNames = @($current.Keys)
    foreach ($name in $currentNames) {
        if (-not $Snapshot.Contains([string]$name)) {
            [Environment]::SetEnvironmentVariable([string]$name, $null, 'Process')
        }
    }
    foreach ($entry in $Snapshot.GetEnumerator()) {
        if (
            $current.Contains([string]$entry.Key) -and
            [string]::Equals([string]$current[[string]$entry.Key], [string]$entry.Value, [StringComparison]::Ordinal)
        ) {
            continue
        }
        [Environment]::SetEnvironmentVariable([string]$entry.Key, [string]$entry.Value, 'Process')
    }
}

function Test-SensitiveEnvironmentName([string]$Name) {
    return ($Name -match '(?i)(TOKEN|PASSWORD|SECRET|API[_-]?KEY|ACCESS[_-]?KEY|PRIVATE[_-]?KEY|SIGNING[_-]?KEY|CREDENTIAL|AUTHORIZATION|COOKIE|(^|[_-])PAT($|[_-]))')
}

function Invoke-WithIsolatedEnvironment {
    [CmdletBinding()]
    param(
        [System.Collections.IDictionary]$Overrides,
        [scriptblock]$Action
    )

    $snapshot = Get-ProcessEnvironmentSnapshot
    $childEnvironment = @{}
    foreach ($entry in $snapshot.GetEnumerator()) {
        $childEnvironment[[string]$entry.Key] = [string]$entry.Value
    }
    $clearedNames = New-Object 'System.Collections.Generic.List[string]'
    $assignedNames = New-Object 'System.Collections.Generic.List[string]'
    try {
        foreach ($name in @($childEnvironment.Keys)) {
            $textName = [string]$name
            $prefixIsolated = $textName.StartsWith('VITE_', [StringComparison]::OrdinalIgnoreCase)
            $npmConfig = $textName.StartsWith('NPM_CONFIG_', [StringComparison]::OrdinalIgnoreCase)
            $projectState = $textName.StartsWith('PROJECT_HEALTH_', [StringComparison]::OrdinalIgnoreCase)
            $sensitive = Test-SensitiveEnvironmentName $textName
            $serviceConfig = $textName -match '^(?i:MYSQL_|POSTGRES_|DATABASE_|DB_|HIVE_|GIT_CONFIG_)'
            $knownRuntimeState = $textName -match '^(?i:CURATED_DATA_ROOT|REPORTS_ROOT|API_DATA_BACKEND|GITHUB_API_URL|GITEE_API_URL|GITLAB_API_URL|PYTEST_ADDOPTS|NODE_OPTIONS|NODE_PATH|PYTHONHOME|PYTHONSTARTUP|VIRTUAL_ENV|CONDA_PREFIX|CONDA_DEFAULT_ENV|DESKTOP_BUILD_TEST_POWERSHELL|GIT_ASKPASS|SSH_ASKPASS|SSH_AUTH_SOCK|HTTP_PROXY|HTTPS_PROXY|ALL_PROXY|NO_PROXY)$'
            if ($prefixIsolated -or $npmConfig -or $projectState -or $sensitive -or $serviceConfig -or $knownRuntimeState) {
                $childEnvironment.Remove($textName)
                $clearedNames.Add($textName)
            }
        }
        foreach ($entry in $Overrides.GetEnumerator()) {
            $childEnvironment[[string]$entry.Key] = [string]$entry.Value
            $assignedNames.Add([string]$entry.Key)
        }
        $context = [pscustomobject]@{
            clearedNames = @($clearedNames.ToArray())
            assignedNames = @($assignedNames.ToArray())
            environment = $childEnvironment
        }
        return (& $Action $context)
    }
    finally {
        Restore-ProcessEnvironmentSnapshot $snapshot
    }
}

function Get-OutputSummary([object[]]$Output, [string]$StageName) {
    $text = (@($Output | ForEach-Object { [string]$_ }) -join "`n")
    $counts = @{}
    $powerShellVersion = $null

    if ($StageName -eq 'python-tests') {
        foreach ($match in [regex]::Matches(
            $text,
            '(?i)(?<count>[0-9]+)\s+(?<kind>passed|failed|skipped|xfailed|xpassed|error)s?\b'
        )) {
            $kind = $match.Groups['kind'].Value.ToLowerInvariant()
            $counts[$kind] = [int]$match.Groups['count'].Value
        }
    }
    elseif ($StageName -eq 'frontend-test') {
        foreach ($kind in @('tests', 'pass', 'fail', 'cancelled', 'skipped', 'todo')) {
            $match = [regex]::Match(
                $text,
                ('(?im)^\s*[^\r\n]*?\b' + [regex]::Escape($kind) + '\s+([0-9]+)\s*$')
            )
            if ($match.Success) {
                $counts[$kind] = [int]$match.Groups[1].Value
            }
        }
    }
    $versionMatch = [regex]::Match($text, '(?m)^PowerShellVersion=([0-9]+(?:\.[0-9]+){1,3})\s*$')
    if ($versionMatch.Success) {
        $powerShellVersion = $versionMatch.Groups[1].Value
    }

    return [pscustomobject]@{
        outputLineCount = @($Output).Count
        testCounts = $counts
        powerShellVersion = $powerShellVersion
    }
}

function Quote-ProcessArgument([string]$Argument) {
    $builder = New-Object System.Text.StringBuilder
    [void]$builder.Append('"')
    $backslashes = 0
    foreach ($character in $Argument.ToCharArray()) {
        if ($character -eq [char]92) {
            $backslashes++
        }
        elseif ($character -eq [char]34) {
            [void]$builder.Append(('\' * (($backslashes * 2) + 1)))
            [void]$builder.Append('"')
            $backslashes = 0
        }
        else {
            if ($backslashes -gt 0) {
                [void]$builder.Append(('\' * $backslashes))
                $backslashes = 0
            }
            [void]$builder.Append($character)
        }
    }
    if ($backslashes -gt 0) {
        [void]$builder.Append(('\' * ($backslashes * 2)))
    }
    [void]$builder.Append('"')
    return $builder.ToString()
}

function Join-ProcessArguments([string[]]$Arguments) {
    return (@($Arguments | ForEach-Object { Quote-ProcessArgument ([string]$_) }) -join ' ')
}

function Invoke-ValidationCommand {
    [CmdletBinding()]
    param(
        [string]$Name,
        [string]$Executable,
        [string[]]$Arguments,
        [string]$WorkingDirectory,
        [System.Collections.IDictionary]$Environment,
        [string]$ShellExecutable,
        [string]$RunnerScript,
        [scriptblock]$Runner
    )

    $resolved = $Executable
    $commandInfo = $null
    if ($null -eq $Runner) {
        $commandInfo = Get-Command -Name $Executable -ErrorAction SilentlyContinue | Select-Object -First 1
        if ($commandInfo) {
            $resolved = $commandInfo.Source
            if ([string]::IsNullOrWhiteSpace($resolved)) {
                $resolved = $commandInfo.Name
            }
        }
    }

    $result = [ordered]@{
        name = $Name
        command = (@($resolved) + @($Arguments)) -join ' '
        status = 'failed'
        exitCode = 1
        failureKind = $null
        errorType = $null
        outputLineCount = 0
        testCounts = @{}
        powerShellVersion = $null
    }
    if ($null -eq $Runner -and -not $commandInfo) {
        $result.command = (@($Executable) + @($Arguments)) -join ' '
        $result.status = 'tool-missing'
        $result.exitCode = 127
        $result.failureKind = 'tool-missing'
        return [pscustomobject]$result
    }

    $output = @()
    $process = $null
    try {
        if ($null -ne $Runner) {
            $result.exitCode = [int](& $Runner $resolved $Arguments)
        }
        else {
            $launchExecutable = $resolved
            $launchArguments = @($Arguments)
            $extension = [IO.Path]::GetExtension($resolved)
            if ($extension -match '(?i)^\.(ps1|cmd|bat)$') {
                $argumentJson = ConvertTo-Json -InputObject ([string[]]$Arguments) -Compress
                $argumentBase64 = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($argumentJson))
                $launchExecutable = $ShellExecutable
                $launchArguments = @(
                    '-NoLogo', '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass',
                    '-File', $RunnerScript, '-Executable', $resolved, '-ArgumentsBase64', $argumentBase64
                )
            }

            $startInfo = New-Object System.Diagnostics.ProcessStartInfo
            $startInfo.FileName = $launchExecutable
            $startInfo.Arguments = Join-ProcessArguments $launchArguments
            $startInfo.WorkingDirectory = $WorkingDirectory
            $startInfo.UseShellExecute = $false
            $startInfo.CreateNoWindow = $true
            $startInfo.RedirectStandardOutput = $true
            $startInfo.RedirectStandardError = $true
            $startInfo.StandardOutputEncoding = [Text.Encoding]::UTF8
            $startInfo.StandardErrorEncoding = [Text.Encoding]::UTF8
            $processEnvironment = $startInfo.EnvironmentVariables
            $processEnvironment.Clear()
            foreach ($entry in $Environment.GetEnumerator()) {
                $processEnvironment[[string]$entry.Key] = [string]$entry.Value
            }

            $process = New-Object System.Diagnostics.Process
            $process.StartInfo = $startInfo
            if (-not $process.Start()) {
                throw 'The child process did not start.'
            }
            $stdoutTask = $process.StandardOutput.ReadToEndAsync()
            $stderrTask = $process.StandardError.ReadToEndAsync()
            $process.WaitForExit()
            $stdout = $stdoutTask.Result
            $stderr = $stderrTask.Result
            $output = @($stdout -split "`r?`n") + @($stderr -split "`r?`n")
            $result.exitCode = [int]$process.ExitCode
        }
        if ($result.exitCode -eq 0) {
            $result.status = 'passed'
        }
        else {
            $result.failureKind = 'nonzero-exit'
        }
    }
    catch {
        $result.status = 'failed'
        $result.failureKind = 'command-exception'
        $result.errorType = $_.Exception.GetType().FullName
        if ($result.errorType -match 'OperationCanceled|PipelineStopped') {
            $result.exitCode = 130
            $result.failureKind = 'cancelled'
        }
        else {
            $result.exitCode = 1
        }
    }
    finally {
        if ($process) {
            try {
                if (-not $process.HasExited) {
                    $process.Kill()
                    $process.WaitForExit()
                }
            }
            catch {
            }
            $process.Dispose()
        }
    }

    $summary = Get-OutputSummary $output $Name
    $result.outputLineCount = $summary.outputLineCount
    $result.testCounts = $summary.testCounts
    $result.powerShellVersion = $summary.powerShellVersion
    return [pscustomobject]$result
}

function Invoke-ValidationPlan {
    [CmdletBinding()]
    param(
        [object[]]$Stages,
        [scriptblock]$StageRunner
    )

    $results = New-Object 'System.Collections.Generic.List[object]'
    $firstFailure = $null
    $exitCode = 0
    foreach ($stage in $Stages) {
        $result = & $StageRunner $stage
        $results.Add($result)
        if ($result.status -ne 'passed') {
            $firstFailure = $result
            if ($null -ne $result.exitCode -and [int]$result.exitCode -ne 0) {
                $exitCode = [int]$result.exitCode
            }
            else {
                $exitCode = 1
            }
            break
        }
    }
    return [pscustomobject]@{
        results = @($results.ToArray())
        firstFailure = $firstFailure
        exitCode = $exitCode
    }
}

function Write-ValidationReport([string]$Path, [System.Collections.IDictionary]$Report) {
    $Report.updatedAtUtc = [DateTime]::UtcNow.ToString('o')
    $json = ConvertTo-Json -InputObject $Report -Depth 10
    Set-Content -LiteralPath $Path -Value $json -Encoding UTF8
}

function Remove-OwnedShortTemporaryRoot([string]$RepositoryRoot, [string]$TemporaryRoot) {
    if ([string]::IsNullOrWhiteSpace($TemporaryRoot) -or -not (Test-Path -LiteralPath $TemporaryRoot)) {
        return
    }
    $expectedParent = [IO.Path]::GetFullPath((Join-Path $RepositoryRoot 'build')).TrimEnd('\', '/')
    $resolvedTarget = [IO.Path]::GetFullPath($TemporaryRoot)
    $actualParent = [IO.Path]::GetDirectoryName($resolvedTarget).TrimEnd('\', '/')
    $targetName = [IO.Path]::GetFileName($resolvedTarget)
    $item = Get-Item -LiteralPath $resolvedTarget -Force
    if (
        [string]::Equals($actualParent, $expectedParent, [StringComparison]::OrdinalIgnoreCase) -and
        $targetName -match '^vl-[0-9a-f]{8}$' -and
        ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) -eq 0
    ) {
        Remove-Item -LiteralPath $resolvedTarget -Recurse -Force
    }
    else {
        throw 'Refusing to remove a temporary path outside its generated build directory.'
    }
}

function Get-InstalledPowerShellEngines {
    $engines = New-Object 'System.Collections.Generic.List[object]'
    foreach ($entry in @(
        @{ name = 'windows-powershell-5.1'; command = 'powershell.exe' },
        @{ name = 'powershell-7'; command = 'pwsh.exe' }
    )) {
        $command = Get-Command -Name $entry.command -ErrorAction SilentlyContinue | Select-Object -First 1
        if ($command) {
            $source = $command.Source
            if ([string]::IsNullOrWhiteSpace($source)) {
                $source = $command.Name
            }
        $engines.Add([pscustomobject]@{
            name = $entry.name
            executable = $source
            available = $true
            version = $null
            })
        }
    }
    return @($engines.ToArray())
}

function Resolve-RequiredExecutable([string[]]$Names) {
    foreach ($name in $Names) {
        $command = Get-Command -Name $name -ErrorAction SilentlyContinue | Select-Object -First 1
        if ($command) {
            if (-not [string]::IsNullOrWhiteSpace($command.Source)) {
                return [string]$command.Source
            }
            return [string]$command.Name
        }
    }
    return $Names[0]
}

function Invoke-LocalVerification {
    [CmdletBinding()]
    param(
        [string[]]$RequestedStages,
        [string]$RequestedEvidenceName
    )

    $ErrorActionPreference = 'Stop'
    $minimumPowerShell = [version]'5.1'
    if ($PSVersionTable.PSVersion -lt $minimumPowerShell) {
        [Console]::Error.WriteLine('verify_local.ps1 requires Windows PowerShell 5.1 or PowerShell 7.')
        return 2
    }
    if ([Environment]::OSVersion.Platform -ne [PlatformID]::Win32NT) {
        [Console]::Error.WriteLine('verify_local.ps1 is supported on Windows only.')
        return 2
    }

    $repoRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
    if ($null -ne $RequestedStages) {
        $RequestedStages = @($RequestedStages | ForEach-Object { $_ -split ',' } | ForEach-Object { $_.Trim() })
    }
    $validStageNames = @(
        'powershell-syntax', 'python-tests', 'python-compile', 'cli-main-help',
        'cli-curated-import-help', 'frontend-test', 'frontend-build', 'desktop-boundaries'
    )
    if ($null -ne $RequestedStages -and $RequestedStages.Count -gt 0) {
        $uniqueStageNames = @($RequestedStages | Select-Object -Unique)
        if ($uniqueStageNames.Count -ne $RequestedStages.Count) {
            [Console]::Error.WriteLine('A stage may be selected only once.')
            return 2
        }
        foreach ($requestedStage in $RequestedStages) {
            if ($validStageNames -notcontains $requestedStage) {
                [Console]::Error.WriteLine('Unknown stage: {0}. Valid stages: {1}', $requestedStage, ($validStageNames -join ', '))
                return 2
            }
        }
    }
    $buildRoot = Join-Path $repoRoot 'build'
    $acceptanceRoot = Join-Path $buildRoot 'acceptance'
    $pythonExecutable = Resolve-RequiredExecutable @('python.exe', 'python')
    $npmExecutable = Resolve-RequiredExecutable @('npm.ps1', 'npm.cmd', 'npm')
    $currentPowerShell = [Diagnostics.Process]::GetCurrentProcess().MainModule.FileName
    $engines = @(Get-InstalledPowerShellEngines)
    if (-not ($engines | Where-Object { [string]::Equals($_.executable, $currentPowerShell, [StringComparison]::OrdinalIgnoreCase) })) {
        $engineName = if ($PSVersionTable.PSEdition -eq 'Desktop') { 'windows-powershell-5.1' } else { 'powershell-7' }
        $engines += [pscustomobject]@{ name = $engineName; executable = $currentPowerShell; available = $true; version = $PSVersionTable.PSVersion.ToString() }
    }

    if ([string]::IsNullOrWhiteSpace($RequestedEvidenceName)) {
        $evidenceName = 'local-validation-{0}-{1}' -f `
            [DateTime]::UtcNow.ToString('yyyyMMddTHHmmssZ'),
            [guid]::NewGuid().ToString('N').Substring(0, 8)
    }
    else {
        $evidenceName = $RequestedEvidenceName
    }
    if ($evidenceName -notmatch '^[A-Za-z0-9][A-Za-z0-9._-]{0,79}$') {
        [Console]::Error.WriteLine('EvidenceName must be a simple directory name using letters, numbers, dot, underscore, or hyphen.')
        return 2
    }
    $evidenceRoot = Join-Path $acceptanceRoot $evidenceName
    if (Test-Path -LiteralPath $evidenceRoot) {
        [Console]::Error.WriteLine('The requested evidence directory already exists; choose a new name.')
        return 2
    }
    $relativeEvidence = 'build/acceptance/' + $evidenceName
    $git = Get-Command -Name 'git.exe' -ErrorAction SilentlyContinue | Select-Object -First 1
    if (-not $git) {
        [Console]::Error.WriteLine('git.exe is required to verify that the evidence directory is ignored.')
        return 127
    }
    $ignoreCheck = Invoke-WithIsolatedEnvironment -Overrides @{
        'HOME' = ''
        'USERPROFILE' = ''
        'APPDATA' = ''
        'LOCALAPPDATA' = ''
        'API_DATA_BACKEND' = 'files'
        'HIVE_QUERY_ENABLED' = 'false'
        'GIT_CONFIG_COUNT' = '1'
        'GIT_CONFIG_KEY_0' = 'safe.directory'
        'GIT_CONFIG_VALUE_0' = $repoRoot
    } -Action {
        param($context)
        Invoke-ValidationCommand `
            -Name 'evidence-ignore-check' `
            -Executable $git.Source `
            -Arguments @('-C', $repoRoot, 'check-ignore', '--quiet', '--', $relativeEvidence) `
            -WorkingDirectory $repoRoot `
            -Environment $context.environment `
            -ShellExecutable $currentPowerShell
    }
    $ignoreExitCode = [int]$ignoreCheck.exitCode
    if ($ignoreExitCode -ne 0) {
        [Console]::Error.WriteLine('The evidence path is not ignored by Git; refusing to write validation outputs.')
        return 2
    }

    if (-not (Test-Path -LiteralPath $buildRoot -PathType Container)) {
        New-Item -ItemType Directory -Path $buildRoot -ErrorAction Stop | Out-Null
    }
    $buildItem = Get-Item -LiteralPath $buildRoot -Force
    if (($buildItem.Attributes -band [IO.FileAttributes]::ReparsePoint) -ne 0) {
        [Console]::Error.WriteLine('The build directory is a link or junction; refusing to write validation evidence.')
        return 2
    }
    if (-not (Test-Path -LiteralPath $acceptanceRoot -PathType Container)) {
        New-Item -ItemType Directory -Path $acceptanceRoot -ErrorAction Stop | Out-Null
    }
    $acceptanceItem = Get-Item -LiteralPath $acceptanceRoot -Force
    if (($acceptanceItem.Attributes -band [IO.FileAttributes]::ReparsePoint) -ne 0) {
        [Console]::Error.WriteLine('The acceptance directory is a link or junction; refusing to write validation evidence.')
        return 2
    }

    New-Item -ItemType Directory -Path $evidenceRoot -ErrorAction Stop | Out-Null
    $blankWorkingDirectory = Join-Path $evidenceRoot 'cwd'
    New-Item -ItemType Directory -Path $blankWorkingDirectory -ErrorAction Stop | Out-Null
    # Keep deeply nested curated import fixtures below the Windows path limit.
    $shortTemporaryRoot = Join-Path $buildRoot ('vl-' + [guid]::NewGuid().ToString('N').Substring(0, 8))
    if (Test-Path -LiteralPath $shortTemporaryRoot) {
        [Console]::Error.WriteLine('A generated temporary path already exists; refusing to reuse it.')
        return 2
    }
    New-Item -ItemType Directory -Path $shortTemporaryRoot -ErrorAction Stop | Out-Null
    $temporaryHome = Join-Path $shortTemporaryRoot 'h'
    $temporaryAppData = Join-Path $shortTemporaryRoot 'a'
    $temporaryLocalAppData = Join-Path $shortTemporaryRoot 'l'
    $temporaryNpmCache = Join-Path $shortTemporaryRoot 'n'
    $temporaryDotnetHome = Join-Path $shortTemporaryRoot 'd'
    $temporaryFrontendDist = Join-Path $shortTemporaryRoot 'f'
    foreach ($path in @($temporaryHome, $temporaryAppData, $temporaryLocalAppData, $temporaryNpmCache, $temporaryDotnetHome, $temporaryFrontendDist)) {
        New-Item -ItemType Directory -Path $path -ErrorAction Stop | Out-Null
    }
    $temporaryNpmConfig = Join-Path $shortTemporaryRoot 'npmrc'
    $temporaryNpmGlobalConfig = Join-Path $shortTemporaryRoot 'npm-globalrc'
    Set-Content -LiteralPath $temporaryNpmConfig -Value '' -Encoding ASCII
    Set-Content -LiteralPath $temporaryNpmGlobalConfig -Value '' -Encoding ASCII
    $parserHelper = Join-Path $shortTemporaryRoot 'p.ps1'
    $parserSource = @'
param([string]$TargetPath)
$tokens = $null
$parseErrors = $null
[System.Management.Automation.Language.Parser]::ParseFile($TargetPath, [ref]$tokens, [ref]$parseErrors) | Out-Null
if ($parseErrors.Count -gt 0) {
    [Console]::Error.WriteLine('PowerShell parse errors: {0}', $parseErrors.Count)
    exit 3
}
if ($PSVersionTable.PSVersion.Major -eq 5 -and $PSVersionTable.PSVersion.Minor -lt 1) {
    exit 4
}
if ($PSVersionTable.PSVersion.Major -eq 6) {
    exit 4
}
[Console]::Out.WriteLine(('PowerShellVersion=' + $PSVersionTable.PSVersion.ToString()))
exit 0
'@
    Set-Content -LiteralPath $parserHelper -Value $parserSource -Encoding UTF8
    $runnerHelper = Join-Path $shortTemporaryRoot 'r.ps1'
    $runnerSource = @'
param([string]$Executable, [string]$ArgumentsBase64)
$ErrorActionPreference = 'Continue'
$json = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($ArgumentsBase64))
# Windows PowerShell emits a JSON array as one pipeline item; a pipeline cast
# joins all argv into one string. Language foreach preserves each argument.
$arguments = @(foreach ($argument in (ConvertFrom-Json -InputObject $json)) { [string]$argument })
& $Executable @arguments
if ($null -ne $LASTEXITCODE) {
    exit [int]$LASTEXITCODE
}
exit 0
'@
    Set-Content -LiteralPath $runnerHelper -Value $runnerSource -Encoding UTF8

    $stageCatalog = @{}
    $stageCatalog['python-tests'] = [pscustomobject]@{
        name = 'python-tests'; executable = $pythonExecutable
        arguments = @('-m', 'pytest', '-p', 'no:cacheprovider', '-c', (Join-Path $repoRoot 'pytest.ini'), (Join-Path $repoRoot 'tests'), '-q', '-rs', '--basetemp', (Join-Path $shortTemporaryRoot 'p'))
        workingDirectory = $blankWorkingDirectory
    }
    $stageCatalog['python-compile'] = [pscustomobject]@{
        name = 'python-compile'; executable = $pythonExecutable
        arguments = @('-m', 'compileall', '-q', (Join-Path $repoRoot 'src'), (Join-Path $repoRoot 'tests'), (Join-Path $repoRoot 'scripts'))
        workingDirectory = $blankWorkingDirectory
    }
    $stageCatalog['cli-main-help'] = [pscustomobject]@{
        name = 'cli-main-help'; executable = $pythonExecutable
        arguments = @('-m', 'project_health', '--help')
        workingDirectory = $blankWorkingDirectory
    }
    $stageCatalog['cli-curated-import-help'] = [pscustomobject]@{
        name = 'cli-curated-import-help'; executable = $pythonExecutable
        arguments = @('-m', 'project_health', 'curated-import', '--help')
        workingDirectory = $blankWorkingDirectory
    }
    $stageCatalog['frontend-test'] = [pscustomobject]@{
        name = 'frontend-test'; executable = $npmExecutable
        arguments = @('--prefix', (Join-Path $repoRoot 'frontend'), 'test')
        workingDirectory = $blankWorkingDirectory
    }
    $stageCatalog['frontend-build'] = [pscustomobject]@{
        name = 'frontend-build'; executable = $npmExecutable
        arguments = @('--prefix', (Join-Path $repoRoot 'frontend'), 'run', 'build', '--', '--outDir', $temporaryFrontendDist)
        workingDirectory = $blankWorkingDirectory
    }
    $stageCatalog['desktop-boundaries'] = [pscustomobject]@{
        name = 'desktop-boundaries'; executable = $currentPowerShell
        arguments = @('-NoLogo', '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-File', (Join-Path $repoRoot 'scripts/validate_desktop_build_boundaries.ps1'))
        workingDirectory = $blankWorkingDirectory
    }

    if ($null -eq $RequestedStages -or $RequestedStages.Count -eq 0) {
        $scope = 'default-full'
        $selectedNames = @('powershell-syntax', 'python-tests', 'python-compile', 'cli-main-help', 'cli-curated-import-help', 'frontend-test', 'frontend-build', 'desktop-boundaries')
    }
    else {
        $scope = 'targeted'
        $selectedNames = @($RequestedStages)
    }

    $stages = New-Object 'System.Collections.Generic.List[object]'
    foreach ($name in $selectedNames) {
        if ($name -eq 'powershell-syntax') {
            foreach ($engine in $engines) {
                $stages.Add([pscustomobject]@{
                    name = ('powershell-syntax-' + $engine.name)
                    executable = $engine.executable
                    arguments = @('-NoLogo', '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-File', $parserHelper, (Join-Path $PSScriptRoot 'verify_local.ps1'))
                    workingDirectory = $blankWorkingDirectory
                })
            }
        }
        else {
            $stages.Add($stageCatalog[$name])
        }
    }

    $repoPythonPath = @((Join-Path $repoRoot 'src'), $repoRoot) -join [IO.Path]::PathSeparator
    $safeEnvironment = @{
        'PYTHONPATH' = $repoPythonPath
        'PYTHONUTF8' = '1'
        'PYTHONIOENCODING' = 'utf-8'
        'PYTHON_DOTENV_DISABLED' = '1'
        'TEMP' = $shortTemporaryRoot
        'TMP' = $shortTemporaryRoot
        'TMPDIR' = $shortTemporaryRoot
        'HOME' = $temporaryHome
        'USERPROFILE' = $temporaryHome
        'APPDATA' = $temporaryAppData
        'LOCALAPPDATA' = $temporaryLocalAppData
        'NPM_CONFIG_CACHE' = $temporaryNpmCache
        'NPM_CONFIG_USERCONFIG' = $temporaryNpmConfig
        'NPM_CONFIG_GLOBALCONFIG' = $temporaryNpmGlobalConfig
        'NPM_CONFIG_OFFLINE' = 'true'
        'NPM_CONFIG_AUDIT' = 'false'
        'NPM_CONFIG_FUND' = 'false'
        'DOTNET_CLI_HOME' = $temporaryDotnetHome
        'API_DATA_BACKEND' = 'files'
        'HIVE_QUERY_ENABLED' = 'false'
        'GIT_CONFIG_COUNT' = '1'
        'GIT_CONFIG_KEY_0' = 'safe.directory'
        'GIT_CONFIG_VALUE_0' = $repoRoot
        'PROJECT_HEALTH_HOME' = $temporaryHome
        'PROJECT_HEALTH_DATA_DIR' = (Join-Path $temporaryHome 'data')
        'CURATED_DATA_ROOT' = (Join-Path $temporaryHome 'curated')
        'REPORTS_ROOT' = (Join-Path $temporaryHome 'reports')
    }
    $reportPath = Join-Path $evidenceRoot 'validation.json'
    $report = [ordered]@{
        schemaVersion = 1
        createdAtUtc = [DateTime]::UtcNow.ToString('o')
        updatedAtUtc = $null
        repositoryRoot = $repoRoot
        scope = $scope
        requestedStages = @($RequestedStages)
        selectedStages = @($selectedNames)
        evidenceDirectory = $evidenceRoot
        workingDirectory = $blankWorkingDirectory
        workingDirectoryInitiallyEmpty = $true
        powershellHostVersion = $PSVersionTable.PSVersion.ToString()
        availablePowerShells = @($engines)
        isolation = [ordered]@{
            processEnvironmentRestoredInFinally = $true
            valuesRecorded = $false
            scrubbedVariableNames = @()
            assignedVariableNames = @()
            pythonPath = $repoPythonPath
            pythonUtf8 = '1'
            backend = 'files'
            temporaryRoot = $shortTemporaryRoot
        }
        preflightChecks = @($ignoreCheck)
        stages = @()
        firstFailure = $null
        status = 'running'
        exitCode = $null
    }

    Write-ValidationReport $reportPath $report
    $stageResults = New-Object 'System.Collections.Generic.List[object]'
    $actionFailure = $null
    try {
        $planResult = Invoke-WithIsolatedEnvironment -Overrides $safeEnvironment -Action {
            param($isolationContext)
            $report.isolation.scrubbedVariableNames = @($isolationContext.clearedNames | Sort-Object -Unique)
            $report.isolation.assignedVariableNames = @($isolationContext.assignedNames | Sort-Object -Unique)
            Write-ValidationReport $reportPath $report
            return (Invoke-ValidationPlan -Stages @($stages.ToArray()) -StageRunner {
                param($stage)
                $stageResult = Invoke-ValidationCommand `
                    -Name $stage.name `
                    -Executable $stage.executable `
                    -Arguments $stage.arguments `
                    -WorkingDirectory $stage.workingDirectory `
                    -Environment $isolationContext.environment `
                    -ShellExecutable $currentPowerShell `
                    -RunnerScript $runnerHelper
                if ($stageResult.powerShellVersion) {
                    $engineName = $stage.name.Substring('powershell-syntax-'.Length)
                    foreach ($engine in $engines) {
                        if ($engine.name -eq $engineName) {
                            $engine.version = $stageResult.powerShellVersion
                        }
                    }
                }
                $stageResults.Add($stageResult)
                $report.stages = @($stageResults.ToArray())
                if ($stageResult.status -ne 'passed' -and $null -eq $report.firstFailure) {
                    $report.firstFailure = $stageResult
                }
                Write-ValidationReport $reportPath $report
                return $stageResult
            })
        }
    }
    catch {
        $errorType = $_.Exception.GetType().FullName
        $exitCode = if ($errorType -match 'OperationCanceled|PipelineStopped') { 130 } else { 1 }
        $actionFailure = [pscustomobject]@{
            name = 'runner'
            command = 'local validation runner'
            status = 'failed'
            exitCode = $exitCode
            failureKind = if ($exitCode -eq 130) { 'cancelled' } else { 'runner-exception' }
            errorType = $errorType
            outputLineCount = 0
            testCounts = @{}
        }
        $stageResults.Add($actionFailure)
        $report.stages = @($stageResults.ToArray())
        if ($null -eq $report.firstFailure) {
            $report.firstFailure = $actionFailure
        }
        $planResult = [pscustomobject]@{ results = @($stageResults.ToArray()); firstFailure = $report.firstFailure; exitCode = $exitCode }
    }
    finally {
        Remove-OwnedShortTemporaryRoot -RepositoryRoot $repoRoot -TemporaryRoot $shortTemporaryRoot
    }

    $report.stages = @($stageResults.ToArray())
    $report.firstFailure = $planResult.firstFailure
    $report.exitCode = [int]$planResult.exitCode
    $report.status = if ($report.exitCode -eq 0) { 'passed' } else { 'failed' }
    Write-ValidationReport $reportPath $report

    Write-Host ('范围：{0}' -f $scope)
    foreach ($stageResult in $report.stages) {
        $countText = ''
        if ($stageResult.testCounts.Count -gt 0) {
            $countText = '；计数=' + (($stageResult.testCounts.GetEnumerator() | Sort-Object Name | ForEach-Object { '{0}:{1}' -f $_.Name, $_.Value }) -join ',')
        }
        Write-Host ('{0}: {1}, exit={2}{3}' -f $stageResult.name, $stageResult.status, $stageResult.exitCode, $countText)
    }
    Write-Host ('证据目录：{0}' -f $evidenceRoot)
    if ($report.firstFailure) {
        Write-Host ('首个失败：{0}，exit={1}，类型={2}' -f $report.firstFailure.name, $report.firstFailure.exitCode, $report.firstFailure.failureKind)
    }
    return [int]$report.exitCode
}

$isDotSourced = $MyInvocation.InvocationName -eq '.'
if (-not $isDotSourced) {
    try {
        $exitCode = Invoke-LocalVerification -RequestedStages $Stage -RequestedEvidenceName $EvidenceName
        if ($null -eq $exitCode) {
            $exitCode = 1
        }
    }
    catch {
        [Console]::Error.WriteLine('Local validation stopped with an exception type: {0}', $_.Exception.GetType().FullName)
        $exitCode = 1
    }
    exit $exitCode
}
