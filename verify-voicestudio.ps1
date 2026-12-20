<#
.SYNOPSIS
    Verify the local VoiceStudio API and measure live TTS + STT latency for GuidAI Voice Assist.
#>
[CmdletBinding()]
param(
    [string]$BaseUrl = 'http://127.0.0.1:3900',
    [string]$ApiKey = 'local',
    [string]$OutWav = "$env:TEMP\guidai-voicestudio-check.wav"
)

$ErrorActionPreference = 'Stop'
$Headers = @{ Authorization = "Bearer $ApiKey" }

Write-Host "==> 1. Checking VoiceStudio health at $BaseUrl/health" -ForegroundColor Cyan
$health = Invoke-RestMethod -Uri "$BaseUrl/health" -Headers $Headers -TimeoutSec 10
$health | ConvertTo-Json -Depth 5

Write-Host "`n==> 2. Listing available voices at $BaseUrl/v1/audio/voices" -ForegroundColor Cyan
$voices = Invoke-RestMethod -Uri "$BaseUrl/v1/audio/voices" -Headers $Headers -TimeoutSec 10
Write-Host ("Voices found: {0}" -f $voices.voices.Count)
$voices.voices | Select-Object -First 6 voice_id, name, type | Format-Table -AutoSize

Write-Host "`n==> 3. Testing live TTS (POST /v1/audio/speech)" -ForegroundColor Cyan
$body = @{
    model = 'tts-1'
    input = 'Welcome to GuidAI Voice Assist. Your local speech engine is connected.'
    voice = 'default'
    response_format = 'wav'
    language = 'en'
} | ConvertTo-Json
$sw = [System.Diagnostics.Stopwatch]::StartNew()
Invoke-WebRequest -Uri "$BaseUrl/v1/audio/speech" -Method Post -Headers $Headers -ContentType 'application/json' -Body $body -OutFile $OutWav -TimeoutSec 120
$sw.Stop()
$size = (Get-Item $OutWav).Length
Write-Host ("TTS OK: {0} bytes written to {1} in {2} ms" -f $size, $OutWav, $sw.ElapsedMilliseconds) -ForegroundColor Green

Write-Host "`n==> 4. Testing live STT round-trip (POST /v1/audio/transcriptions)" -ForegroundColor Cyan
$py = Join-Path $PSScriptRoot 'backend\.venv\Scripts\python.exe'
if (Test-Path $py) {
    & $py -c "import time, httpx; t0=time.perf_counter(); f=open(r'$OutWav','rb'); r=httpx.post('$BaseUrl/v1/audio/transcriptions', files={'file':('check.wav',f,'audio/wav')}, data={'model':'whisper-1','response_format':'verbose_json'}, headers={'Authorization':'Bearer $ApiKey'}, timeout=120); print(f'STT HTTP {r.status_code} in {int((time.perf_counter()-t0)*1000)} ms:'); print(r.text[:600])"
} else {
    Write-Warning "backend\.venv python not found; skipping STT round-trip test."
}
