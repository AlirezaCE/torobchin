# Refresh the Torob price basis (all categories) and log the run.
#
# The catalog drops offers that have not been seen for 72 hours
# (OFFER_MAX_AGE_HOURS), so this has to run at least every 3 days. The daily
# refresh is now the compose service `prices` (manage.py price_scheduler);
# this script stays for manual runs (and for the old Windows scheduled task
# "Torobchin price refresh" until that is disabled). A run started here while
# another one is going exits 5 without contacting Torob (run lock), and every
# run is recorded as a PriceRun (trigger "manual").
#
#   backend\scripts\refresh_prices.ps1 [delayMs] [categories]
#
# Must use the project venv: the system-wide Python has no Django/httpx.
# Log: %LOCALAPPDATA%\Torobchin\torob-prices.log
#
# Torob limits bursts with HTTP 490 and its quota depends on what this IP did
# in the last hour or so: the first scheduled run (started 30 min after a manual
# one) lost 28 of its 65 searches. Failed searches are therefore repeated after
# a cool-down (--retries), so one run ends with the whole catalog refreshed.
#
# torob_prices exits 4 when it finished and wrote its prices but more than
# --max-failed (5) searches still failed after the retries: the log gets a
# "TOO MANY FAILED SEARCHES" line and the run still counts as written.
# After a run that wrote prices (exit 0 or 4), old price snapshots are
# downsampled (prune_snapshots). Every run ends with a freshness check
# (price_age): when the newest real price is older than 48 h the log gets a line
# starting with "STALE PRICES", when under 75% of the catalog has a valid real
# price one starting with "LOW PRICE COVERAGE".
param(
    [string]$DelayMs = '8000',
    [string]$Categories = '',
    [int]$Retries = 2,
    [int]$RetryWaitMin = 25
)

$backend = Split-Path -Parent $PSScriptRoot
$python = Join-Path $backend '.venv\Scripts\python.exe'
$logDir = Join-Path $env:LOCALAPPDATA 'Torobchin'
$log = Join-Path $logDir 'torob-prices.log'
New-Item -ItemType Directory -Force $logDir | Out-Null

# prices expire after 72 h: keep only the last few weeks of daily runs
if ((Test-Path $log) -and ((Get-Item $log).Length -gt 2MB)) { Remove-Item $log -Force }

$env:PYTHONUTF8 = '1'
$env:PYTHONIOENCODING = 'utf-8'
$manage = Join-Path $backend 'manage.py'
$args = @($manage, 'torob_prices', '--delay-ms', $DelayMs, '--size', '100', '--retries', "$Retries", '--retry-wait-min', "$RetryWaitMin")
if ($Categories) { $args += @('--categories', $Categories) }

"===== $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') refresh_prices -DelayMs $DelayMs -Categories '$Categories' -Retries $Retries -RetryWaitMin $RetryWaitMin =====" |
    Out-File -FilePath $log -Append -Encoding utf8

if (-not (Test-Path $python)) {
    "ERROR: project venv not found: $python" | Out-File -FilePath $log -Append -Encoding utf8
    exit 2
}

# The run is only useful if the database is reachable, and it spends ~9 minutes
# of Torob requests before its first write. Check the port first (Docker
# Desktop not running = nothing to write to), so a failed day costs nothing
# and is simply retried at the next scheduled run.
$envFile = Join-Path $backend '.env'
$dbHost = '127.0.0.1'; $dbPort = 5433
if (Test-Path $envFile) {
    $m = Select-String -Path $envFile -Pattern '^DATABASE_URL=postgres://[^@]+@([^:/]+):(\d+)/' | Select-Object -First 1
    if ($m) { $dbHost = $m.Matches[0].Groups[1].Value; $dbPort = [int]$m.Matches[0].Groups[2].Value }
}
$client = New-Object System.Net.Sockets.TcpClient
try {
    $client.Connect($dbHost, $dbPort)
    $client.Close()
} catch {
    "ERROR: database $dbHost`:$dbPort is not accepting connections (Docker Desktop not running?) - nothing was refreshed" |
        Out-File -FilePath $log -Append -Encoding utf8
    exit 3
}

# stdout+stderr -> log. $ErrorActionPreference stays at its default: a line on
# stderr of a native command must not abort the script.
& $python @args 2>&1 | ForEach-Object { "$_" } | Out-File -FilePath $log -Append -Encoding utf8
$code = $LASTEXITCODE
"exit=$code" | Out-File -FilePath $log -Append -Encoding utf8
if ($code -eq 4) {
    "WARNING: TOO MANY FAILED SEARCHES (torob_prices exit=4) - prices that were found are written" |
        Out-File -FilePath $log -Append -Encoding utf8
}
if ($code -eq 5) {
    # the run lock (PostgreSQL advisory lock) is held by another run, e.g. the
    # compose `prices` service: nothing was fetched
    "WARNING: ANOTHER RUN IS IN PROGRESS (torob_prices exit=5) - nothing was fetched" |
        Out-File -FilePath $log -Append -Encoding utf8
}

# keep the price history small (only after a run that wrote prices)
if ($code -eq 0 -or $code -eq 4) {
    & $python $manage prune_snapshots 2>&1 | ForEach-Object { "$_" } | Out-File -FilePath $log -Append -Encoding utf8
    "prune_snapshots exit=$LASTEXITCODE" | Out-File -FilePath $log -Append -Encoding utf8
}

# freshness alarm: price_age prints "STALE PRICES: ..." / "LOW PRICE COVERAGE: ..."
# and exits 1 when the newest real price is older than 48 h or too few products
# have a valid real price; a crash of the check itself is logged too
$ageLines = @(& $python $manage price_age --max-hours 48 2>&1 | ForEach-Object { "$_" })
$ageCode = $LASTEXITCODE
$ageLines | Out-File -FilePath $log -Append -Encoding utf8
if ($ageCode -ne 0 -and -not ($ageLines -match '^(STALE PRICES|LOW PRICE COVERAGE)')) {
    "STALE PRICES: freshness check failed (price_age exit=$ageCode)" | Out-File -FilePath $log -Append -Encoding utf8
}
exit $code
