Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$projectRoot = [System.IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$composeFile = Join-Path $projectRoot 'docker-compose.mysql.yml'
$envFile = Join-Path $projectRoot '.env'
$apiTables = @('curated_runs', 'curated_metrics', 'curated_health', 'aggregate_reports')
$script:dockerEndpointArguments = @()

function ConvertFrom-DotEnvValue {
    param([Parameter(Mandatory)][string]$RawValue)

    $value = $RawValue.TrimStart()
    if ($value.Length -eq 0) {
        return ''
    }

    $quote = [char]0
    if ($value[0] -eq [char]34 -or $value[0] -eq [char]39) {
        $quote = $value[0]
    }
    if ($quote -eq [char]0) {
        if ($value.Contains('$')) {
            throw 'invalid environment file'
        }
        for ($index = 0; $index -lt $value.Length; $index++) {
            if ($value[$index] -eq '#' -and ($index -eq 0 -or [char]::IsWhiteSpace($value[$index - 1]))) {
                $value = $value.Substring(0, $index)
                break
            }
        }
        return $value.TrimEnd()
    }

    $closingIndex = -1
    for ($index = 1; $index -lt $value.Length; $index++) {
        if ($value[$index] -eq [char]92 -and $index + 1 -lt $value.Length -and
            ($quote -eq [char]34 -or $value[$index + 1] -eq $quote)) {
            $index++
            continue
        }
        if ($value[$index] -eq $quote) {
            $closingIndex = $index
            break
        }
    }
    if ($closingIndex -lt 0) {
        throw 'invalid environment file'
    }

    $suffix = $value.Substring($closingIndex + 1)
    if ($suffix.Length -gt 0 -and
        (-not [char]::IsWhiteSpace($suffix[0]) -or $suffix.TrimStart().Length -gt 0 -and
            -not $suffix.TrimStart().StartsWith('#'))) {
        throw 'invalid environment file'
    }

    $body = $value.Substring(1, $closingIndex - 1)
    if ($quote -eq [char]34 -and $body.Contains('$')) {
        throw 'invalid environment file'
    }
    $builder = [System.Text.StringBuilder]::new()
    for ($index = 0; $index -lt $body.Length; $index++) {
        $character = $body[$index]
        if ($character -eq [char]92 -and $index + 1 -lt $body.Length) {
            $next = $body[$index + 1]
            if ($quote -eq [char]34) {
                switch ($next) {
                    ([char]92) { [void]$builder.Append([char]92); $index++; continue }
                    ([char]34) { [void]$builder.Append([char]34); $index++; continue }
                    'n' { [void]$builder.Append("`n"); $index++; continue }
                    'r' { [void]$builder.Append("`r"); $index++; continue }
                    't' { [void]$builder.Append("`t"); $index++; continue }
                }
            } elseif ($next -eq $quote) {
                [void]$builder.Append($quote)
                $index++
                continue
            }
        }
        [void]$builder.Append($character)
    }
    return $builder.ToString()
}

function ConvertTo-MySqlStringContent {
    param([Parameter(Mandatory)][string]$Value)

    $builder = [System.Text.StringBuilder]::new()
    foreach ($character in $Value.ToCharArray()) {
        switch ([int]$character) {
            0  { [void]$builder.Append('\0') }
            8  { [void]$builder.Append('\b') }
            9  { [void]$builder.Append('\t') }
            10 { [void]$builder.Append('\n') }
            13 { [void]$builder.Append('\r') }
            26 { [void]$builder.Append('\Z') }
            34 { [void]$builder.Append('\"') }
            39 { [void]$builder.Append("\'") }
            92 { [void]$builder.Append('\\') }
            default { [void]$builder.Append($character) }
        }
    }
    return $builder.ToString()
}

function Read-RequiredEnvironment {
    param([Parameter(Mandatory)][string]$Path)

    $requiredKeys = @('MYSQL_DATABASE', 'MYSQL_USER', 'MYSQL_API_USER', 'MYSQL_API_PASSWORD')
    $values = @{}
    $fallbackKeys = @()
    foreach ($key in $requiredKeys) {
        $processValue = [Environment]::GetEnvironmentVariable($key, 'Process')
        if ($null -ne $processValue) {
            $values[$key] = $processValue
        } else {
            $fallbackKeys += $key
        }
    }

    if ($fallbackKeys.Count -gt 0) {
        if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) {
            throw 'invalid environment file'
        }
        foreach ($line in [System.IO.File]::ReadAllLines($Path, [System.Text.Encoding]::UTF8)) {
            $match = [regex]::Match($line, '^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)$')
            if (-not $match.Success -or $match.Groups[1].Value -cnotin $fallbackKeys) {
                continue
            }
            $key = $match.Groups[1].Value
            if ($values.ContainsKey($key)) {
                throw 'invalid environment file'
            }
            $values[$key] = ConvertFrom-DotEnvValue -RawValue $match.Groups[2].Value
        }
        foreach ($key in $fallbackKeys) {
            if (-not $values.ContainsKey($key)) {
                throw 'invalid environment file'
            }
        }
    }
    return $values
}

function Invoke-Docker {
    param(
        [Parameter(Mandatory)][string[]]$Arguments,
        [AllowNull()][string]$InputText
    )

    $previousEncoding = $OutputEncoding
    try {
        if ($PSBoundParameters.ContainsKey('InputText')) {
            $OutputEncoding = [System.Text.UTF8Encoding]::new($false)
            $result = @($InputText | & docker @Arguments 2>$null)
            $exitCode = $LASTEXITCODE
        } else {
            $result = @(& docker @Arguments 2>$null)
            $exitCode = $LASTEXITCODE
        }
    } catch {
        throw 'docker compose command failed'
    } finally {
        $OutputEncoding = $previousEncoding
    }
    if ($exitCode -ne 0) {
        throw 'docker command failed'
    }
    return $result
}

function Invoke-Compose {
    param(
        [Parameter(Mandatory)][string[]]$Arguments,
        [AllowNull()][string]$InputText
    )

    $composeArguments = $script:dockerEndpointArguments + @('compose', '--project-directory', $projectRoot, '--file', $composeFile) + $Arguments
    if ($PSBoundParameters.ContainsKey('InputText')) {
        return Invoke-Docker -Arguments $composeArguments -InputText $InputText
    }
    return Invoke-Docker -Arguments $composeArguments
}

function Assert-LocalDockerEndpoint {
    $dockerContext = [Environment]::GetEnvironmentVariable('DOCKER_CONTEXT')
    $dockerHost = [Environment]::GetEnvironmentVariable('DOCKER_HOST')
    if (-not [string]::IsNullOrWhiteSpace($dockerContext)) {
        $contextName = $dockerContext.Trim()
        $endpointRows = @(Invoke-Docker -Arguments @('context', 'inspect', $contextName, '--format', '{{.Endpoints.docker.Host}}'))
        $script:dockerEndpointArguments = @('--context', $contextName)
    } elseif (-not [string]::IsNullOrWhiteSpace($dockerHost)) {
        $endpointRows = @($dockerHost.Trim())
        $script:dockerEndpointArguments = @('--host', $dockerHost.Trim())
    } else {
        $contextRows = @(Invoke-Docker -Arguments @('context', 'show'))
        if ($contextRows.Count -ne 1 -or [string]::IsNullOrWhiteSpace([string]$contextRows[0])) {
            throw 'docker endpoint is not local'
        }
        $contextName = ([string]$contextRows[0]).Trim()
        $endpointRows = @(Invoke-Docker -Arguments @('context', 'inspect', $contextName, '--format', '{{.Endpoints.docker.Host}}'))
        $script:dockerEndpointArguments = @('--context', $contextName)
    }
    $endpoint = if ($endpointRows.Count -eq 1) { ([string]$endpointRows[0]).Trim() } else { '' }
    $isLocalUnix = $endpoint -match '^(?i:unix://.+)$'
    $isLocalNamedPipe = $endpoint -match '^(?i:npipe:////\./pipe/[^/\\]+)$'
    if (-not ($isLocalUnix -or $isLocalNamedPipe)) {
        throw 'docker endpoint is not local'
    }
}

try {
    $environment = Read-RequiredEnvironment -Path $envFile
    $databaseName = [string]$environment['MYSQL_DATABASE']
    $writeUser = [string]$environment['MYSQL_USER']
    $apiUser = [string]$environment['MYSQL_API_USER']
    $apiPassword = [string]$environment['MYSQL_API_PASSWORD']

    if (-not [regex]::IsMatch($databaseName, '\A[A-Za-z0-9_]{1,64}\z') -or
        -not [regex]::IsMatch($writeUser, '\A[A-Za-z0-9_]{1,32}\z') -or
        [string]::IsNullOrEmpty($apiUser) -or
        -not [regex]::IsMatch($apiUser, '\A[A-Za-z0-9_]{1,32}\z') -or
        $apiUser -ieq 'root' -or $apiUser -ieq $writeUser -or
        [string]::IsNullOrEmpty($apiPassword)) {
        throw 'invalid provisioning configuration'
    }

    Assert-LocalDockerEndpoint

    $containerRows = @(Invoke-Compose -Arguments @('ps', '--all', '--format', 'json', 'mysql'))
    $containerText = ($containerRows -join "`n").Trim()
    if ([string]::IsNullOrWhiteSpace($containerText)) {
        throw 'mysql service is not healthy'
    }
    if ($containerText.StartsWith('[')) {
        # Windows PowerShell 5.1 does not unroll the array that ConvertFrom-Json
        # returns, so wrapping it in @() keeps .Count at 1 and makes the
        # multi-container check below fail open. Assign it directly instead.
        # Keep this file ASCII-only: it has no UTF-8 BOM and PS 5.1 reads it as ANSI.
        $containers = ConvertFrom-Json -InputObject $containerText
        if ($containers -isnot [System.Array]) {
            $containers = @($containers)
        }
    } else {
        $containers = @(
            foreach ($row in ($containerText -split "`r?`n")) {
                if (-not [string]::IsNullOrWhiteSpace($row)) {
                    ConvertFrom-Json -InputObject $row
                }
            }
        )
    }
    if ($containers.Count -ne 1 -or $containers[0].Service -cne 'mysql' -or
        $containers[0].State -cne 'running' -or $containers[0].Health -cne 'healthy') {
        throw 'mysql service is not healthy'
    }

    $publishedPorts = @(
        Invoke-Compose -Arguments @('port', 'mysql', '3306') |
            ForEach-Object { ([string]$_).Trim() } |
            Where-Object { $_.Length -gt 0 }
    )
    if ($publishedPorts.Count -ne 1 -or
        $publishedPorts[0] -notmatch '^(127\.0\.0\.1|\[?::1\]?):\d+$') {
        throw 'mysql port is not loopback-only'
    }

    # Use a local single-admin maintenance window: a concurrent external GRANT can race this preflight; final SHOW GRANTS detects it but is not atomic.
    $account = "'$apiUser'@'%'"
    $mysqlCommand = 'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" exec mysql --protocol=socket -uroot --database=mysql --default-character-set=utf8mb4 --batch --skip-column-names'
    $rolePreflightSql = @"
SELECT CONCAT('READONLY_ROLE_EDGE:', FROM_USER, '@', FROM_HOST) FROM mysql.role_edges WHERE TO_USER = '$apiUser' AND TO_HOST = '%';
SELECT CONCAT('READONLY_DEFAULT_ROLE:', DEFAULT_ROLE_USER, '@', DEFAULT_ROLE_HOST) FROM mysql.default_roles WHERE USER = '$apiUser' AND HOST = '%';
SELECT CONCAT('READONLY_LOG_RAW:', @@GLOBAL.log_raw);
SELECT CONCAT('READONLY_MANDATORY_ROLES:', @@GLOBAL.mandatory_roles);
SELECT 'READONLY_ROLE_PREFLIGHT_OK';
"@
    $preflightOutput = @(Invoke-Compose -Arguments @('exec', '-T', 'mysql', 'sh', '-c', $mysqlCommand) -InputText $rolePreflightSql)
    $logRawRows = @($preflightOutput | Where-Object { ([string]$_) -match '^READONLY_LOG_RAW:(0|OFF)$' })
    $mandatoryRoleRows = @($preflightOutput | Where-Object { ([string]$_) -ceq 'READONLY_MANDATORY_ROLES:' })
    $markerRows = @($preflightOutput | Where-Object { ([string]$_) -ceq 'READONLY_ROLE_PREFLIGHT_OK' })
    if ($preflightOutput.Count -ne 3 -or $logRawRows.Count -ne 1 -or
        $mandatoryRoleRows.Count -ne 1 -or $markerRows.Count -ne 1) {
        throw 'mysql preflight failed'
    }

    $escapedPassword = ConvertTo-MySqlStringContent -Value $apiPassword
    $statements = [System.Collections.Generic.List[string]]::new()
    $statements.Add("SET SESSION sql_mode = TRIM(BOTH ',' FROM REPLACE(CONCAT(',', @@SESSION.sql_mode, ','), ',NO_BACKSLASH_ESCAPES,', ','));")
    $statements.Add("CREATE USER IF NOT EXISTS $account IDENTIFIED BY '$escapedPassword';")
    $statements.Add("ALTER USER $account IDENTIFIED BY '$escapedPassword';")
    $statements.Add("REVOKE ALL PRIVILEGES, GRANT OPTION FROM $account;")
    $statements.Add("SET DEFAULT ROLE NONE TO $account;")
    foreach ($table in $apiTables) {
        $statements.Add("GRANT SELECT ON ``$databaseName``.``$table`` TO $account;")
    }
    $statements.Add("SELECT 'READONLY_GRANTS_BEGIN';")
    $statements.Add("SHOW GRANTS FOR $account;")
    $statements.Add("SELECT 'READONLY_GRANTS_END';")
    $statements.Add("SELECT CONCAT('READONLY_ROLE_EDGE:', FROM_USER, '@', FROM_HOST) FROM mysql.role_edges WHERE TO_USER = '$apiUser' AND TO_HOST = '%';")
    $statements.Add("SELECT CONCAT('READONLY_DEFAULT_ROLE:', DEFAULT_ROLE_USER, '@', DEFAULT_ROLE_HOST) FROM mysql.default_roles WHERE USER = '$apiUser' AND HOST = '%';")
    $sql = ($statements -join "`n") + "`n"
    $sqlOutput = @(Invoke-Compose -Arguments @('exec', '-T', 'mysql', 'sh', '-c', $mysqlCommand) -InputText $sql)

    $expectedGrants = @("GRANT USAGE ON *.* TO ``$apiUser``@``%``")
    foreach ($table in $apiTables) {
        $expectedGrants += "GRANT SELECT ON ``$databaseName``.``$table`` TO ``$apiUser``@``%``"
    }
    $actualGrants = [System.Collections.Generic.List[string]]::new()
    $otherOutput = [System.Collections.Generic.List[string]]::new()
    $readingGrants = $false
    $sawGrantEnd = $false
    foreach ($line in $sqlOutput) {
        $text = ([string]$line).Trim()
        if ($text -ceq 'READONLY_GRANTS_BEGIN') {
            $readingGrants = $true
            continue
        }
        if ($text -ceq 'READONLY_GRANTS_END') {
            $readingGrants = $false
            $sawGrantEnd = $true
            continue
        }
        if ($readingGrants -and $text.Length -gt 0) {
            $actualGrants.Add($text)
        } elseif ($text.StartsWith('READONLY_ROLE_EDGE:') -or $text.StartsWith('READONLY_DEFAULT_ROLE:')) {
            $otherOutput.Add($text)
        } elseif ($text.Length -gt 0) {
            $otherOutput.Add($text)
        }
    }
    $sortedActual = @($actualGrants | Sort-Object -CaseSensitive)
    $sortedExpected = @($expectedGrants | Sort-Object -CaseSensitive)
    if (-not $sawGrantEnd -or $otherOutput.Count -ne 0 -or
        $sortedActual.Count -ne $sortedExpected.Count -or
        [string]::Join("`n", $sortedActual) -cne [string]::Join("`n", $sortedExpected)) {
        throw 'mysql grants are not read-only'
    }

    $summary = [ordered]@{
        status = 'success'
        service = 'mysql'
        privileges = 'table_select'
        tables = $apiTables
    }
    [Console]::Out.WriteLine(($summary | ConvertTo-Json -Compress -Depth 3))
    exit 0
} catch {
    [Console]::Out.WriteLine('{"status":"failed","error":"mysql read-only provisioning failed"}')
    exit 1
}
