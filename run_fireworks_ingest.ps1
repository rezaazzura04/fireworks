<#
.SYNOPSIS
FireWorks scheduled FIRMS ingest wrapper (Task Scheduler action). Runs `python -m scripts.ingest_once` once.

.DESCRIPTION
Exit codes (the Task's LastTaskResult):
    0   ingest ok
    1   ingest failed or partial        (from ingest_once)
    2   config error                    (from ingest_once)
    3   SKIPPED: another run holds the ingest lock. Not a failure; the lock expires on its own (TTL).
    97  wrapper timeout: python was killed (process tree) after -TimeoutSeconds
    98  python.exe not found
    99  wrapper error (log folder not writable, unexpected exception)

Every run writes one log file first, before any check, so every exit code leaves a trace.
-TimeoutSeconds must sit inside the window (about 6.4 min .. 15 min) derived from FirmsClient defaults
(timeout 30 s, 3 retries, 3 sources) and the 15-minute cadence. Keep the Task's ExecutionTimeLimit a little
ABOVE it (for example 12 min) so this timeout fires first and writes its log line.
Defaults reproduce the paths used so far; the Task action needs no arguments.
#>
[CmdletBinding()]
param(
    [string]$Backend = "C:\fw-run\FireWorks\backend",
    [string]$LogDir = "C:\fw-run\logs\ingest",
    [string]$Python = "",
    [ValidateRange(5, 1700)][int]$TimeoutSeconds = 600,
    [ValidateRange(1, 3650)][int]$RetentionDays = 30
)

$ErrorActionPreference = "Stop"
if (-not $Python) { $Python = Join-Path $Backend ".venv\Scripts\python.exe" }

$code = 99
$log = $null
$stdout = $null
$stderr = $null

function Write-Log([string]$Text) {
    # A failing log write must never change the exit code.
    try { $Text | Out-File -LiteralPath $script:log -Append -Encoding utf8 } catch { }
}

function Remove-OldLogs {
    try {
        $cut = (Get-Date).AddDays(-$RetentionDays)
        Get-ChildItem -LiteralPath $LogDir -Filter "ingest-*.log" -File |
            Where-Object { $_.LastWriteTime -lt $cut } | Remove-Item -Force
        # stdout/stderr temp files are normally removed in `finally`; a hard kill can leave them behind
        $tmpCut = (Get-Date).AddDays(-1)
        Get-ChildItem -LiteralPath $LogDir -File |
            Where-Object { $_.Name -match '^(stdout|stderr)-.*\.tmp$' -and $_.LastWriteTime -lt $tmpCut } |
            Remove-Item -Force
    }
    catch { Write-Log "WARN: log retention failed: $($_.Exception.Message)" }
}

function Stop-ProcessTree($p) {
    try {
        $tk = Get-Command taskkill.exe -ErrorAction SilentlyContinue
        if ($tk) { & $tk.Source /PID $p.Id /T /F | Out-Null } else { $p.Kill($true) }
    }
    catch { Write-Log "WARN: kill failed: $($_.Exception.Message)" }
    try { [void]$p.WaitForExit(10000) } catch { }
}

# --- bootstrap: the log comes first ------------------------------------------------------------
try {
    New-Item -ItemType Directory -Path $LogDir -Force | Out-Null
    $stamp = Get-Date -Format "yyyyMMdd-HHmmss-fff"
    $log = Join-Path $LogDir "ingest-$stamp.log"
    $stdout = Join-Path $LogDir "stdout-$stamp.tmp"
    $stderr = Join-Path $LogDir "stderr-$stamp.tmp"
    "FireWorks scheduled ingest" | Out-File -LiteralPath $log -Encoding utf8
    Write-Log "Started: $(Get-Date -Format o)"
    Write-Log "Timeout: ${TimeoutSeconds}s | Retention: ${RetentionDays}d | Python: $Python"
}
catch {
    $fallback = Join-Path ([System.IO.Path]::GetTempPath()) "fireworks-ingest-bootstrap.log"
    try { "$(Get-Date -Format o) bootstrap failed: $($_ | Out-String)" | Out-File -LiteralPath $fallback -Append -Encoding utf8 } catch { }
    exit 99
}

# --- run ----------------------------------------------------------------------------------------
try {
    Remove-OldLogs
    if (-not (Test-Path -LiteralPath $Python)) {
        Write-Log "ERROR: python not found: $Python"
        $code = 98
    }
    else {
        $proc = Start-Process -FilePath $Python -ArgumentList @("-m", "scripts.ingest_once") `
            -WorkingDirectory $Backend -PassThru -NoNewWindow `
            -RedirectStandardOutput $stdout -RedirectStandardError $stderr
        $null = $proc.Handle   # keeps the handle so ExitCode stays readable (Windows PowerShell 5.1)
        if ($proc.WaitForExit($TimeoutSeconds * 1000)) {
            $proc.WaitForExit()
            $code = $proc.ExitCode
            if ($code -isnot [int]) {   # an empty ExitCode must never turn into `exit 0`
                Write-Log "ERROR: python exit code unavailable (got '$code')"
                $code = 99
            }
        }
        else {
            Write-Log "ERROR: python still running after ${TimeoutSeconds}s; killing process tree (pid $($proc.Id)). The ingest lock stays held until its TTL expires."
            Stop-ProcessTree $proc
            $code = 97
        }
        Write-Log "=== PYTHON STDOUT ==="
        if (Test-Path -LiteralPath $stdout) { Get-Content -LiteralPath $stdout | Out-File -LiteralPath $log -Append -Encoding utf8 }
        Write-Log "=== PYTHON STDERR ==="
        if (Test-Path -LiteralPath $stderr) { Get-Content -LiteralPath $stderr | Out-File -LiteralPath $log -Append -Encoding utf8 }
    }
}
catch {
    Write-Log (($_ | Out-String))
    $code = 99
}
finally {
    Remove-Item -LiteralPath $stdout, $stderr -Force -ErrorAction SilentlyContinue
}

$result = switch ($code) {
    0 { "OK" }
    1 { "INGEST_FAILED_OR_PARTIAL" }
    2 { "CONFIG_ERROR" }
    3 { "SKIPPED_BUSY (another run holds the lock; not a failure)" }
    97 { "WRAPPER_TIMEOUT" }
    98 { "PYTHON_MISSING" }
    99 { "WRAPPER_ERROR" }
    default { "UNKNOWN" }
}
Write-Log "Finished: $(Get-Date -Format o)"
Write-Log "EXIT_CODE=$code"
Write-Log "RESULT=$result"
exit $code
