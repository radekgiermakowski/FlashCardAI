param(
    [switch]$SkipInstall,
    [switch]$DryRun,
    [switch]$Attach,
    [int]$BackendPort = 8000,
    [int]$FrontendPort = 5173
)

$ErrorActionPreference = "Stop"

function Write-Step {
    param([string]$Message)
    Write-Host "[START] $Message" -ForegroundColor Cyan
}

function Assert-Command {
    param([string]$Name)
    if (-not (Get-Command $Name -ErrorAction SilentlyContinue)) {
        throw "Required command '$Name' was not found in PATH."
    }
}

function Get-ListeningPid {
    param([int]$Port)
    $pattern = "^\s*TCP\s+\S+:$Port\s+\S+\s+LISTENING\s+(\d+)\s*$"
    $line = netstat -ano | Select-String -Pattern $pattern | Select-Object -First 1
    if (-not $line) {
        return $null
    }
    if ($line.Line -match $pattern) {
        return [int]$Matches[1]
    }
    return $null
}

function Start-InNewWindow {
    param(
        [string]$Title,
        [string]$Command
    )
    $proc = Start-Process -FilePath "powershell.exe" -PassThru -ArgumentList @(
        "-NoExit",
        "-Command",
        "`$host.UI.RawUI.WindowTitle = '$Title'; $Command"
    )
    return $proc
}

$rootDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$backendDir = Join-Path $rootDir "backend"
$frontendDir = Join-Path $rootDir "frontend"
$runDir = Join-Path $rootDir ".run"
$statePath = Join-Path $runDir "launcher_state.json"
$venvDir = Join-Path $backendDir ".venv"
$venvPython = Join-Path $venvDir "Scripts\python.exe"

Write-Step "Checking required commands"
Assert-Command "python"
Assert-Command "node"
Assert-Command "npm"

if (-not $SkipInstall) {
    Write-Step "Preparing backend virtual environment"
    if (-not (Test-Path $venvPython)) {
        & python -m venv $venvDir
    }

    $requirementsPath = Join-Path $backendDir "requirements.txt"
    $requirementsHashPath = Join-Path $venvDir ".requirements.sha256"
    $requirementsHash = (Get-FileHash -Path $requirementsPath -Algorithm SHA256).Hash
    $installedHash = if (Test-Path $requirementsHashPath) {
        Get-Content -Path $requirementsHashPath -ErrorAction SilentlyContinue | Select-Object -First 1
    } else {
        ""
    }
    $installBackendDeps = $requirementsHash -ne $installedHash
    if ($installBackendDeps) {
        Write-Step "Installing backend dependencies"
        & $venvPython -m pip install --upgrade pip
        & $venvPython -m pip install -r $requirementsPath
        Set-Content -Path $requirementsHashPath -Value $requirementsHash -Encoding Ascii
    } else {
        Write-Step "Backend dependencies are up to date"
    }

    $nodeModulesPath = Join-Path $frontendDir "node_modules"
    $packageLockPath = Join-Path $frontendDir "package-lock.json"
    $installFrontendDeps = -not (Test-Path $nodeModulesPath)
    if (-not $installFrontendDeps -and (Test-Path $packageLockPath)) {
        $installFrontendDeps = (Get-Item $packageLockPath).LastWriteTimeUtc -gt (Get-Item $nodeModulesPath).LastWriteTimeUtc
    }
    if ($installFrontendDeps) {
        Write-Step "Installing frontend dependencies"
        Push-Location $frontendDir
        try {
            & npm install
        } finally {
            Pop-Location
        }
    } else {
        Write-Step "Frontend dependencies are up to date"
    }
} else {
    Write-Step "Skipping dependency installation"
}

$backendPython = $venvPython
if (-not (Test-Path $venvPython)) {
    if ($DryRun) {
        Write-Step "Backend virtual environment not found; DryRun will use system python in preview."
        $backendPython = "python"
    } else {
        throw "Backend virtual environment not found at '$venvPython'. Run without -SkipInstall first."
    }
}

$backendCmd = @"
Set-Location -LiteralPath "$backendDir"
& "$backendPython" -m uvicorn main:app --host 127.0.0.1 --port $BackendPort
"@

$frontendCmd = @"
Set-Location -LiteralPath "$frontendDir"
npm run dev -- --host 127.0.0.1 --port $FrontendPort
"@

if ($DryRun) {
    Write-Step "Dry run enabled - commands not started"
    Write-Host ""
    Write-Host "Backend command:" -ForegroundColor Yellow
    Write-Host $backendCmd
    Write-Host ""
    Write-Host "Frontend command:" -ForegroundColor Yellow
    Write-Host $frontendCmd
    exit 0
}

$backendPid = Get-ListeningPid -Port $BackendPort
$backendWindowPid = $null
if ($backendPid) {
    Write-Step "Backend already listening on port $BackendPort (PID: $backendPid)"
} else {
    Write-Step "Starting backend in a new window"
    $backendWindow = Start-InNewWindow -Title "Flashcards Backend ($BackendPort)" -Command $backendCmd
    $backendWindowPid = $backendWindow.Id
}

$frontendPid = Get-ListeningPid -Port $FrontendPort
$frontendWindowPid = $null
if ($frontendPid) {
    Write-Step "Frontend already listening on port $FrontendPort (PID: $frontendPid)"
} else {
    Write-Step "Starting frontend in a new window"
    $frontendWindow = Start-InNewWindow -Title "Flashcards Frontend ($FrontendPort)" -Command $frontendCmd
    $frontendWindowPid = $frontendWindow.Id
}

if (-not (Test-Path $runDir)) {
    New-Item -Path $runDir -ItemType Directory | Out-Null
}
$state = [PSCustomObject]@{
    backend_port         = $BackendPort
    frontend_port        = $FrontendPort
    started_at           = (Get-Date).ToString("o")
    backend_listener_pid = $backendPid
    frontend_listener_pid = $frontendPid
    backend_window_pid   = $backendWindowPid
    frontend_window_pid  = $frontendWindowPid
}
$state | ConvertTo-Json | Set-Content -Path $statePath -Encoding Ascii

Write-Host ""
Write-Host "Application startup initialized." -ForegroundColor Green
Write-Host "Frontend: http://127.0.0.1:$FrontendPort"
Write-Host "Backend:  http://127.0.0.1:$BackendPort"
Write-Host ""
if ($Attach) {
    Write-Host "Managed mode active." -ForegroundColor Green
    Write-Host "Press Ctrl+C in this window to stop both services."
    try {
        while ($true) {
            Start-Sleep -Seconds 1
        }
    } finally {
        Write-Step "Shutdown requested. Running stop routine."
        & (Join-Path $rootDir "stop.ps1") -BackendPort $BackendPort -FrontendPort $FrontendPort
    }
} else {
    Write-Host "To stop cleanly, run: .\\stop.ps1 (or .\\stop.bat)"
}
