param(
    [int]$BackendPort = 8000,
    [int]$FrontendPort = 5173,
    [switch]$DryRun
)

$ErrorActionPreference = "Stop"

function Write-Step {
    param([string]$Message)
    Write-Host "[STOP] $Message" -ForegroundColor Yellow
}

function Get-ListeningPids {
    param([int]$Port)
    $pattern = "^\s*TCP\s+\S+:$Port\s+\S+\s+LISTENING\s+(\d+)\s*$"
    $lines = netstat -ano | Select-String -Pattern $pattern
    $pids = @()
    foreach ($line in $lines) {
        if ($line.Line -match $pattern) {
            $pids += [int]$Matches[1]
        }
    }
    return $pids | Sort-Object -Unique
}

function Stop-TargetPid {
    param(
        [int]$ProcessId,
        [string]$Reason
    )
    if (-not (Get-Process -Id $ProcessId -ErrorAction SilentlyContinue)) {
        Write-Step "PID $ProcessId already stopped ($Reason)"
        return
    }

    if ($DryRun) {
        Write-Step "Dry run: would stop PID $ProcessId ($Reason)"
        return
    }

    try {
        Stop-Process -Id $ProcessId -Force -ErrorAction Stop
        Write-Step "Stopped PID $ProcessId ($Reason)"
    } catch {
        Write-Step "Could not stop PID $ProcessId ($Reason): $($_.Exception.Message)"
    }
}

$rootDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$runDir = Join-Path $rootDir ".run"
$statePath = Join-Path $runDir "launcher_state.json"
$state = $null

if (Test-Path $statePath) {
    try {
        $state = Get-Content -Path $statePath -Raw | ConvertFrom-Json
    } catch {
        Write-Step "Could not read launcher state file, using parameter ports."
    }
}

if ($state) {
    if (-not $PSBoundParameters.ContainsKey("BackendPort") -and $state.backend_port) {
        $BackendPort = [int]$state.backend_port
    }
    if (-not $PSBoundParameters.ContainsKey("FrontendPort") -and $state.frontend_port) {
        $FrontendPort = [int]$state.frontend_port
    }
}

Write-Step "Stopping listeners on backend port $BackendPort"
$backendPids = Get-ListeningPids -Port $BackendPort
if (-not $backendPids) {
    Write-Step "No listener found on backend port $BackendPort"
}
foreach ($listenerPid in $backendPids) {
    Stop-TargetPid -ProcessId $listenerPid -Reason "backend port $BackendPort"
}

Write-Step "Stopping listeners on frontend port $FrontendPort"
$frontendPids = Get-ListeningPids -Port $FrontendPort
if (-not $frontendPids) {
    Write-Step "No listener found on frontend port $FrontendPort"
}
foreach ($listenerPid in $frontendPids) {
    Stop-TargetPid -ProcessId $listenerPid -Reason "frontend port $FrontendPort"
}

if ($state) {
    if ($state.backend_window_pid) {
        Stop-TargetPid -ProcessId ([int]$state.backend_window_pid) -Reason "backend launcher window"
    }
    if ($state.frontend_window_pid) {
        Stop-TargetPid -ProcessId ([int]$state.frontend_window_pid) -Reason "frontend launcher window"
    }
}

if ((Test-Path $statePath) -and (-not $DryRun)) {
    Remove-Item -Path $statePath -Force -ErrorAction SilentlyContinue
}
if ((Test-Path $runDir) -and (-not $DryRun)) {
    $remaining = Get-ChildItem -Path $runDir -Force -ErrorAction SilentlyContinue
    if (-not $remaining) {
        Remove-Item -Path $runDir -Force -ErrorAction SilentlyContinue
    }
}

Write-Host ""
Write-Host "Stop routine finished." -ForegroundColor Green
Write-Host "Checked ports: backend=$BackendPort, frontend=$FrontendPort"
