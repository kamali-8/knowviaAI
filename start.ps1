# ============================================================
# KNOWVIA AI - Single-Command Local Launcher (Windows PowerShell)
# Starts both FastAPI backend (:8000) and Next.js frontend (:3000)
# in the current terminal. Press CTRL+C once to stop both cleanly.
# ============================================================

$ErrorActionPreference = "Stop"

$RootDir = $PSScriptRoot
$BackendDir = Join-Path $RootDir "backend"
$FrontendDir = Join-Path $RootDir "frontend"
$VenvPython = Join-Path $BackendDir ".venv\Scripts\python.exe"
$NodeModules = Join-Path $FrontendDir "node_modules"

# Ensure .env files exist
$RootEnv = Join-Path $RootDir ".env"
$RootEnvExample = Join-Path $RootDir ".env.example"
if (-not (Test-Path $RootEnv) -and (Test-Path $RootEnvExample)) {
    Copy-Item $RootEnvExample $RootEnv
    Write-Host "[SETUP] Created .env from .env.example" -ForegroundColor Cyan
}

$FrontendEnv = Join-Path $FrontendDir ".env.local"
$FrontendEnvExample = Join-Path $FrontendDir ".env.local.example"
if (-not (Test-Path $FrontendEnv) -and (Test-Path $FrontendEnvExample)) {
    Copy-Item $FrontendEnvExample $FrontendEnv
    Write-Host "[SETUP] Created frontend\.env.local from frontend\.env.local.example" -ForegroundColor Cyan
}

# Pre-flight checks
if (-not (Test-Path $VenvPython)) {
    Write-Host "[ERROR] Backend virtual environment not found at: $VenvPython" -ForegroundColor Red
    Write-Host "Run setup first: cd backend; py -3.12 -m venv .venv; .\.venv\Scripts\Activate.ps1; pip install -r requirements.txt" -ForegroundColor Yellow
    exit 1
}

if (-not (Test-Path $NodeModules)) {
    Write-Host "[ERROR] Frontend dependencies not installed at: $NodeModules" -ForegroundColor Red
    Write-Host "Run setup first: cd frontend; npm install" -ForegroundColor Yellow
    exit 1
}

# Free ports warning (non-blocking check)
function Stop-ProcessTree {
    param([int]$ProcessId)
    if ($ProcessId -gt 0) {
        try {
            & taskkill.exe /PID $ProcessId /T /F 2>$null | Out-Null
        } catch {
            # Ignore if already exited
        }
    }
}

Write-Host ""
Write-Host "============================================================" -ForegroundColor Cyan
Write-Host "  KNOWVIA AI - Turn Documents into Intelligence." -ForegroundColor White
Write-Host "============================================================" -ForegroundColor Cyan
Write-Host "  Frontend : http://localhost:3000" -ForegroundColor Green
Write-Host "  Backend  : http://localhost:8000" -ForegroundColor Green
Write-Host "  API Docs : http://localhost:8000/docs" -ForegroundColor Green
Write-Host "  Health   : http://localhost:8000/health" -ForegroundColor Green
Write-Host "------------------------------------------------------------" -ForegroundColor DarkGray
Write-Host "  Press CTRL+C once to stop both servers cleanly." -ForegroundColor Yellow
Write-Host "============================================================" -ForegroundColor Cyan
Write-Host ""

$backendProc = $null
$frontendProc = $null

try {
    # Suppress harmless Hugging Face Windows symlink warning in console output
    $env:HF_HUB_DISABLE_SYMLINKS_WARNING = "1"

    # Start FastAPI backend using the venv Python directly (watch only app/, never .venv/)
    $backendProc = Start-Process `
        -FilePath $VenvPython `
        -ArgumentList "-m", "uvicorn", "app.main:app", "--reload", "--reload-dir", "app", "--host", "0.0.0.0", "--port", "8000" `
        -WorkingDirectory $BackendDir `
        -NoNewWindow `
        -PassThru

    # Start Next.js frontend via cmd.exe /c so npm.cmd works reliably across execution policies
    $frontendProc = Start-Process `
        -FilePath "cmd.exe" `
        -ArgumentList "/c", "npm run dev" `
        -WorkingDirectory $FrontendDir `
        -NoNewWindow `
        -PassThru

    # Monitor both processes in this terminal until CTRL+C or either exits
    while ($true) {
        Start-Sleep -Milliseconds 500
        if ($backendProc.HasExited) {
            Write-Host "`n[KNOWVIA] Backend process exited (code $($backendProc.ExitCode)). Stopping frontend..." -ForegroundColor Yellow
            break
        }
        if ($frontendProc.HasExited) {
            Write-Host "`n[KNOWVIA] Frontend process exited (code $($frontendProc.ExitCode)). Stopping backend..." -ForegroundColor Yellow
            break
        }
    }
}
finally {
    Write-Host "`n[KNOWVIA] Shutting down backend and frontend..." -ForegroundColor Cyan
    if ($null -ne $backendProc -and -not $backendProc.HasExited) {
        Stop-ProcessTree -ProcessId $backendProc.Id
    }
    if ($null -ne $frontendProc -and -not $frontendProc.HasExited) {
        Stop-ProcessTree -ProcessId $frontendProc.Id
    }
    Write-Host "[KNOWVIA] Both servers stopped." -ForegroundColor Green
}
