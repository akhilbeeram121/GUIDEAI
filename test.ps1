<#
.SYNOPSIS
    Run GuidAI's automated checks and print a pass/fail summary.

.DESCRIPTION
    Backend: ruff, migration check, pytest. Frontend: type check, lint, unit tests, production build.
    End-to-end: Playwright in Chromium against an isolated server with labelled demo fixtures.
    Every step runs even if an earlier one fails; the exit code is 1 when any step fails.

.PARAMETER SkipE2E
    Skip the Playwright browser tests.

.PARAMETER Evals
    Also run the rule-based AI evaluation suite (reports in backend\eval_reports).

.EXAMPLE
    .\test.ps1 -SkipE2E
#>
[CmdletBinding()]
param(
    [switch]$SkipE2E,
    [switch]$SkipBackend,
    [switch]$SkipFrontend,
    [switch]$Evals
)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

$Root = $PSScriptRoot
$OnWindows = ($PSVersionTable.PSEdition -eq 'Desktop') -or $IsWindows
$Backend = Join-Path $Root 'backend'
$Frontend = Join-Path $Root 'frontend'
$VenvPython = if ($OnWindows) { Join-Path $Backend '.venv\Scripts\python.exe' } else { Join-Path $Backend '.venv/bin/python' }
if (-not (Test-Path $VenvPython)) { throw 'backend\.venv was not found. Run .\setup.ps1 first.' }
if (-not $env:DJANGO_DEBUG) { $env:DJANGO_DEBUG = 'true' }  # management commands below are development checks
$env:GUIDAI_PYTHON = $VenvPython

$results = New-Object System.Collections.Generic.List[object]
function Invoke-Step([string]$Name, [string]$WorkingDirectory, [scriptblock]$Command) {
    Write-Host "`n==> $Name" -ForegroundColor Cyan
    $watch = [System.Diagnostics.Stopwatch]::StartNew()
    $status = 'PASS'
    Push-Location $WorkingDirectory
    try {
        & $Command
        if ($LASTEXITCODE -ne 0) { $status = 'FAIL' }
    }
    catch {
        Write-Host $_ -ForegroundColor Red
        $status = 'FAIL'
    }
    finally { Pop-Location }
    $results.Add([pscustomobject]@{ Step = $Name; Result = $status; Seconds = [math]::Round($watch.Elapsed.TotalSeconds, 1) })
}

if (-not $SkipBackend) {
    Invoke-Step 'Backend lint (ruff)' $Backend { & $VenvPython -m ruff check . }
    Invoke-Step 'Backend migrations are complete' $Backend { & $VenvPython manage.py makemigrations --check --dry-run }
    Invoke-Step 'Backend tests (pytest)' $Backend { & $VenvPython -m pytest -p no:logging }
    if ($Evals) { Invoke-Step 'AI evaluation (rules mode)' $Backend { & $VenvPython manage.py run_ai_evals --mode rules } }
}
if (-not $SkipFrontend) {
    Invoke-Step 'Frontend type check' $Frontend { & npm run typecheck }
    Invoke-Step 'Frontend lint' $Frontend { & npm run lint }
    Invoke-Step 'Frontend unit tests (Vitest)' $Frontend { & npm run test }
    Invoke-Step 'Frontend production build' $Frontend { & npm run build }
}
if (-not $SkipE2E) {
    Invoke-Step 'End-to-end tests (Playwright, Chromium)' $Frontend { & npx playwright test }
}

Write-Host "`nSummary" -ForegroundColor Green
# Fixed-width lines instead of Format-Table, which drops columns when output is redirected.
Write-Host ('{0,-42} {1,-6} {2,9}' -f 'Step', 'Result', 'Seconds')
foreach ($result in $results) {
    $colour = if ($result.Result -eq 'PASS') { 'Green' } else { 'Red' }
    Write-Host ('{0,-42} {1,-6} {2,9}' -f $result.Step, $result.Result, $result.Seconds) -ForegroundColor $colour
}
$failed = @($results | Where-Object { $_.Result -eq 'FAIL' })
if ($failed.Count -gt 0) {
    Write-Host "$($failed.Count) step(s) failed." -ForegroundColor Red
    exit 1
}
Write-Host 'All steps passed.' -ForegroundColor Green
exit 0
