<#
.SYNOPSIS
    Start GuidAI locally: API, background worker, scheduler and the web app.

.DESCRIPTION
    Every listener binds to 127.0.0.1 only. Press Ctrl+C to stop all processes.
    Run .\setup.ps1 once before the first start.

.PARAMETER Demo
    Use labelled demo research fixtures ("Demo data") instead of live providers, and enable the
    developer tools (search outage simulation, scheduler trigger) and the sandbox accounting connector.

.PARAMETER Built
    Build the frontend and let Django serve it at http://127.0.0.1:<ApiPort> (no Vite dev server).

.EXAMPLE
    .\start.ps1 -Demo
#>
[CmdletBinding()]
param(
    [switch]$Demo,
    [switch]$Built,
    [int]$ApiPort = 8000,
    [int]$WebPort = 5173
)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

$Root = $PSScriptRoot
$OnWindows = ($PSVersionTable.PSEdition -eq 'Desktop') -or $IsWindows
$Backend = Join-Path $Root 'backend'
$Frontend = Join-Path $Root 'frontend'
$VenvPython = if ($OnWindows) { Join-Path $Backend '.venv\Scripts\python.exe' } else { Join-Path $Backend '.venv/bin/python' }

if (-not (Test-Path $VenvPython)) { throw 'backend\.venv was not found. Run .\setup.ps1 first.' }
if (-not (Test-Path (Join-Path $Frontend 'node_modules'))) { throw 'frontend\node_modules was not found. Run .\setup.ps1 first.' }
$node = (Get-Command node -ErrorAction Stop).Source

if ($Demo) {
    $env:DJANGO_DEBUG = 'true'
    $env:GUIDAI_DEMO_MODE = 'true'
    $env:GUIDAI_SEARCH_PROVIDER = 'fixture'
    $env:GUIDAI_ENABLE_SANDBOX_CONNECTOR = 'true'
    Write-Host 'Demo mode: research results are labelled fixtures ("Demo data"), not real sources.' -ForegroundColor Yellow
}
$env:PYTHONUNBUFFERED = '1'
$env:GUIDAI_BACKEND_URL = "http://127.0.0.1:$ApiPort"
$env:GUIDAI_FRONTEND_PORT = "$WebPort"

if ($Built) {
    Write-Host 'Building the frontend...'
    Push-Location $Frontend
    try { & npm run build; if ($LASTEXITCODE -ne 0) { throw 'Frontend build failed.' } } finally { Pop-Location }
}

$processes = New-Object System.Collections.Generic.List[System.Diagnostics.Process]
function Start-Part([string]$Name, [string]$File, [string[]]$Arguments, [string]$WorkingDirectory) {
    $process = Start-Process -FilePath $File -ArgumentList $Arguments -WorkingDirectory $WorkingDirectory -NoNewWindow -PassThru
    $processes.Add($process)
    Write-Host ("Started {0,-10} (process {1})" -f $Name, $process.Id)
}

try {
    # --noreload keeps the API a single process, so Ctrl+C stops it cleanly on every platform.
    Start-Part 'API' $VenvPython @('manage.py', 'runserver', "127.0.0.1:$ApiPort", '--noreload') $Backend
    Start-Part 'worker' $VenvPython @('manage.py', 'run_worker') $Backend
    Start-Part 'scheduler' $VenvPython @('manage.py', 'run_scheduler') $Backend
    if (-not $Built) {
        $vite = Join-Path $Frontend 'node_modules/vite/bin/vite.js'
        Start-Part 'web' $node @($vite, '--host', '127.0.0.1', '--port', "$WebPort", '--strictPort') $Frontend
    }
    $url = if ($Built) { "http://127.0.0.1:$ApiPort" } else { "http://127.0.0.1:$WebPort" }
    Write-Host "`nGuidAI is starting at $url" -ForegroundColor Green
    Write-Host "API documentation: http://127.0.0.1:$ApiPort/api/docs/   Press Ctrl+C to stop."
    while ($true) {
        Start-Sleep -Seconds 1
        $stopped = @($processes | Where-Object { $_.HasExited })
        if ($stopped.Count -gt 0) {
            Write-Warning ("A process stopped (id {0}, exit code {1}); shutting down the others." -f $stopped[0].Id, $stopped[0].ExitCode)
            break
        }
    }
}
finally {
    foreach ($process in $processes) {
        if (-not $process.HasExited) { Stop-Process -Id $process.Id -Force -ErrorAction SilentlyContinue }
    }
    Write-Host 'All GuidAI processes stopped.'
}
