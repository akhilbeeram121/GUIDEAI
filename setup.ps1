<#
.SYNOPSIS
    One-time setup for GuidAI (Windows PowerShell 5.1+, or PowerShell 7 on Windows, macOS and Linux).

.DESCRIPTION
    - Creates backend\.venv with Python 3.11-3.13 (uses uv when installed, otherwise the py launcher / python)
    - Installs the Python and Node.js dependencies
    - Creates .env from .env.example with a generated DJANGO_SECRET_KEY and GUIDAI_ENCRYPTION_KEY
    - Migrates the local SQLite database and loads the reviewed requirements library

.PARAMETER Browsers
    Also install the Playwright Chromium browser used by the end-to-end tests.

.PARAMETER Python
    Python executable to use, for example "C:\Python313\python.exe". Auto-detected when omitted.

.EXAMPLE
    .\setup.ps1 -Browsers
#>
[CmdletBinding()]
param(
    [switch]$Browsers,
    [string]$Python
)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

$Root = $PSScriptRoot
$OnWindows = ($PSVersionTable.PSEdition -eq 'Desktop') -or $IsWindows
$Backend = Join-Path $Root 'backend'
$Frontend = Join-Path $Root 'frontend'
$VenvDir = Join-Path $Backend '.venv'
$VenvPython = if ($OnWindows) { Join-Path $VenvDir 'Scripts\python.exe' } else { Join-Path $VenvDir 'bin/python' }

function Write-Step([string]$Message) { Write-Host "`n==> $Message" -ForegroundColor Cyan }

function Invoke-Checked {
    param([Parameter(Mandatory)][string]$File, [string[]]$Arguments = @(), [string]$WorkingDirectory = $Root)
    Push-Location $WorkingDirectory
    try {
        & $File @Arguments
        if ($LASTEXITCODE -ne 0) { throw "'$File $($Arguments -join ' ')' failed with exit code $LASTEXITCODE." }
    }
    finally { Pop-Location }
}

function Get-PythonVersion([string[]]$Command) {
    try {
        $exe = $Command[0]
        $rest = @($Command | Select-Object -Skip 1)
        $output = & $exe @rest -c "import sys; print('%d.%d' % sys.version_info[:2])" 2>$null
        if ($LASTEXITCODE -eq 0 -and $output) { return [version]("$output".Trim()) }
    }
    catch { }
    return $null
}

function Find-Python {
    if ($Python) { return , @($Python) }
    $candidates = if ($OnWindows) {
        @(@('py', '-3.13'), @('py', '-3.12'), @('py', '-3.11'), @('python'))
    }
    else {
        @(@('python3.13'), @('python3.12'), @('python3.11'), @('python3'))
    }
    foreach ($candidate in $candidates) {
        if (-not (Get-Command $candidate[0] -ErrorAction SilentlyContinue)) { continue }
        $version = Get-PythonVersion $candidate
        if ($version -and $version -ge [version]'3.11' -and $version -lt [version]'3.14') { return , $candidate }
    }
    return $null
}

function New-SecretValues {
    $secret = & $VenvPython -c "import secrets; print(secrets.token_urlsafe(50))"
    $fernet = & $VenvPython -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
    return @{ Secret = "$secret".Trim(); Fernet = "$fernet".Trim() }
}

Write-Host 'GuidAI setup' -ForegroundColor Green
Write-Host "Repository: $Root"

# --- Python ---------------------------------------------------------------------------------
Write-Step 'Python virtual environment (backend\.venv)'
$uv = Get-Command uv -ErrorAction SilentlyContinue
if (Test-Path $VenvPython) {
    Write-Host "Using the existing environment: $VenvPython"
}
elseif ($uv -and -not $Python) {
    # uv downloads Python 3.13 if it is not installed.
    Invoke-Checked $uv.Source @('venv', '--python', '3.13', $VenvDir)
}
else {
    $pythonCommand = Find-Python
    if (-not $pythonCommand) {
        throw 'Python 3.11, 3.12 or 3.13 was not found. Install Python 3.13 from https://www.python.org/downloads/ (tick "Add python.exe to PATH") or pass -Python <path>.'
    }
    $exe = $pythonCommand[0]
    $rest = @($pythonCommand | Select-Object -Skip 1)
    Invoke-Checked $exe ($rest + @('-m', 'venv', $VenvDir))
}
$venvVersion = Get-PythonVersion @($VenvPython)
Write-Host "Python $venvVersion"
if (-not $venvVersion -or $venvVersion -lt [version]'3.11' -or $venvVersion -ge [version]'3.14') {
    throw "backend\.venv uses Python $venvVersion. Delete backend\.venv and rerun with Python 3.11-3.13."
}

Write-Step 'Python dependencies (backend\requirements-dev.txt)'
$requirements = Join-Path $Backend 'requirements-dev.txt'
if ($uv -and -not $Python) {
    Invoke-Checked $uv.Source @('pip', 'install', '--python', $VenvPython, '-r', $requirements)
}
else {
    Invoke-Checked $VenvPython @('-m', 'pip', 'install', '--upgrade', 'pip')
    Invoke-Checked $VenvPython @('-m', 'pip', 'install', '-r', $requirements)
}

# --- Node.js --------------------------------------------------------------------------------
Write-Step 'Node.js dependencies (frontend)'
if (-not (Get-Command node -ErrorAction SilentlyContinue)) {
    throw 'Node.js was not found. Install Node.js 22 LTS from https://nodejs.org/ and reopen PowerShell.'
}
$nodeVersion = [version]((& node --version).TrimStart('v'))
Write-Host "Node.js $nodeVersion, npm $(& npm --version)"
if ($nodeVersion -lt [version]'20.16.0') { throw 'Node.js 20.16 or newer is required (22 LTS recommended).' }
if ($nodeVersion -lt [version]'22.12.0') { Write-Warning 'Node.js 22 LTS is recommended; some test tools print engine warnings on Node 20.' }
Invoke-Checked npm @('ci', '--no-audit', '--no-fund') $Frontend
if ($Browsers) {
    Write-Step 'Playwright Chromium (end-to-end tests)'
    Invoke-Checked npx @('playwright', 'install', 'chromium') $Frontend
}

# --- Configuration ----------------------------------------------------------------------------
Write-Step 'Configuration (.env)'
$envFile = Join-Path $Root '.env'
if (Test-Path $envFile) {
    Write-Host '.env already exists; it was left unchanged.'
}
else {
    $values = New-SecretValues
    $text = Get-Content (Join-Path $Root '.env.example') -Raw
    $text = $text -replace '(?m)^DJANGO_SECRET_KEY=\s*$', "DJANGO_SECRET_KEY=$($values.Secret)"
    $text = $text -replace '(?m)^GUIDAI_ENCRYPTION_KEY=\s*$', "GUIDAI_ENCRYPTION_KEY=$($values.Fernet)"
    # UTF-8 without a byte-order mark, on both Windows PowerShell and PowerShell 7.
    [System.IO.File]::WriteAllText($envFile, $text, (New-Object System.Text.UTF8Encoding $false))
    Write-Host 'Created .env with generated keys (DJANGO_DEBUG=true for local development).'
}

# --- Database ---------------------------------------------------------------------------------
Write-Step 'Database migrations and the requirements library'
Invoke-Checked $VenvPython @('manage.py', 'migrate', '--noinput') $Backend
Invoke-Checked $VenvPython @('manage.py', 'seed_library') $Backend

Write-Host "`nSetup complete." -ForegroundColor Green
Write-Host 'Next steps:'
Write-Host '  .\start.ps1          start GuidAI at http://127.0.0.1:5173 (live mode; providers off until configured)'
Write-Host '  .\start.ps1 -Demo    start with labelled demo research data'
Write-Host '  .\test.ps1           run all automated tests (add -SkipE2E to skip the browser tests)'
