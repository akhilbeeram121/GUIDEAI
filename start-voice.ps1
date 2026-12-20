<#
.SYNOPSIS
    Start GuidAI with full Voice Assist support (VoiceStudio + WSL IndicTrans2 + GuidAI API/worker/scheduler/web).

.DESCRIPTION
    Checks whether each local service is already running before launching it, so duplicate
    processes are never created. Reuses the existing start.ps1 script for GuidAI itself.
    All services stay bound to 127.0.0.1 only.

.PARAMETER Demo
    Pass -Demo through to start.ps1.

.PARAMETER Built
    Pass -Built through to start.ps1.

.EXAMPLE
    .\start-voice.ps1
#>
[CmdletBinding()]
param(
    [switch]$Demo,
    [switch]$Built,
    [int]$ApiPort = 8000,
    [int]$WebPort = 5173,
    [string]$VoiceStudioUrl = 'http://127.0.0.1:3900',
    [string]$IndicTransUrl = 'http://127.0.0.1:8100',
    [int]$WaitSeconds = 60
)

$ErrorActionPreference = 'Stop'
$Root = $PSScriptRoot

function Test-Health([string]$Url) {
    try {
        $resp = Invoke-WebRequest -Uri "$Url/health" -UseBasicParsing -TimeoutSec 3
        return $resp.StatusCode -eq 200
    }
    catch {
        return $false
    }
}

Write-Host 'GuidAI Voice Assist startup check' -ForegroundColor Green

# 1. VoiceStudio check
Write-Host "`n==> 1. VoiceStudio ($VoiceStudioUrl)" -ForegroundColor Cyan
if (Test-Health $VoiceStudioUrl) {
    Write-Host 'VoiceStudio is already running and healthy.' -ForegroundColor Green
}
else {
    Write-Warning "VoiceStudio is not responding at $VoiceStudioUrl/health."
    Write-Host 'Please launch the VoiceStudio desktop app (it listens on http://127.0.0.1:3900).' -ForegroundColor Yellow
}

# 2. WSL IndicTrans2 translation server check / start
Write-Host "`n==> 2. WSL IndicTrans2 translation server ($IndicTransUrl)" -ForegroundColor Cyan
if (Test-Health $IndicTransUrl) {
    Write-Host 'IndicTrans2 translation server is already running and healthy.' -ForegroundColor Green
}
else {
    $wsl = Get-Command wsl -ErrorAction SilentlyContinue
    if (-not $wsl) {
        Write-Warning 'WSL was not found. Skipping automatic IndicTrans2 startup.'
    }
    else {
        Write-Host 'Starting ~/guidai-translation/server.py inside Ubuntu WSL...'
        $cmd = 'cd ~/guidai-translation && (nohup ./.venv/bin/python -m uvicorn server:app --host 127.0.0.1 --port 8100 > ~/guidai-translation/server.log 2>&1 &) 2>/dev/null || (nohup python3 -m uvicorn server:app --host 127.0.0.1 --port 8100 > ~/guidai-translation/server.log 2>&1 &)'
        Start-Process -FilePath $wsl.Source -ArgumentList @('-d', 'Ubuntu', '--', 'bash', '-lc', $cmd) -WindowStyle Hidden
        $deadline = (Get-Date).AddSeconds($WaitSeconds)
        while ((Get-Date) -lt $deadline) {
            Start-Sleep -Seconds 2
            if (Test-Health $IndicTransUrl) {
                Write-Host 'IndicTrans2 translation server is now healthy.' -ForegroundColor Green
                break
            }
        }
        if (-not (Test-Health $IndicTransUrl)) {
            Write-Warning "IndicTrans2 did not respond within ${WaitSeconds}s. Check ~/guidai-translation/server.log inside WSL."
        }
    }
}

# 3. Delegate to existing start.ps1 for GuidAI API, worker, scheduler, and Vite web app
Write-Host "`n==> 3. Starting GuidAI (API, worker, scheduler, frontend)" -ForegroundColor Cyan
$startArgs = @('-ApiPort', "$ApiPort", '-WebPort', "$WebPort")
if ($Demo) { $startArgs += '-Demo' }
if ($Built) { $startArgs += '-Built' }
& (Join-Path $Root 'start.ps1') @startArgs
