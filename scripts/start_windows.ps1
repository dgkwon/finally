# Start FinAlly in Docker (Windows PowerShell). Idempotent: safe to run repeatedly.
# Usage: .\scripts\start_windows.ps1 [-Build] [-NoOpen]
param(
    [switch]$Build,
    [switch]$NoOpen
)
# Not 'Stop': Windows PowerShell 5.1 turns redirected native stderr into terminating errors.
$ErrorActionPreference = 'Continue'

$Image = 'finally'
$Container = 'finally'
$Volume = 'finally-data'
$Url = 'http://localhost:8000'
# Poll 127.0.0.1, not localhost: the port is bound to IPv4 loopback only, and PowerShell's
# web cmdlets may try ::1 first and stall until their timeout on every attempt.
$HealthUrl = 'http://127.0.0.1:8000/api/health'

$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    Write-Error 'docker is not installed.'
    exit 1
}
docker info *> $null
if ($LASTEXITCODE -ne 0) {
    Write-Error 'Docker is not running. Start Docker Desktop and retry.'
    exit 1
}

if (-not (Test-Path '.env')) {
    Copy-Item '.env.example' '.env'
    Write-Host 'Created .env from .env.example.'
    Write-Warning 'Set OPENROUTER_API_KEY in .env to enable AI chat; until then chat replies in degraded mode.'
}

docker image inspect $Image *> $null
if ($Build -or $LASTEXITCODE -ne 0) {
    Write-Host "Building image '$Image'..."
    docker build -t $Image .
    if ($LASTEXITCODE -ne 0) { Write-Error 'docker build failed.'; exit 1 }
}

# Replace any existing container (running or stopped); the volume keeps the data.
docker container inspect $Container *> $null
if ($LASTEXITCODE -eq 0) {
    Write-Host "Removing existing container '$Container'..."
    docker rm -f $Container | Out-Null
}

docker run -d `
    --name $Container `
    -v "${Volume}:/app/db" `
    -p 127.0.0.1:8000:8000 `
    --env-file .env `
    -e DB_PATH=/app/db/finally.db `
    $Image | Out-Null
if ($LASTEXITCODE -ne 0) { Write-Error 'docker run failed.'; exit 1 }

Write-Host -NoNewline 'Waiting for FinAlly to start'
$Deadline = (Get-Date).AddSeconds(60)
while ((Get-Date) -lt $Deadline) {
    try {
        $r = Invoke-WebRequest -Uri $HealthUrl -UseBasicParsing -TimeoutSec 3
        if ($r.StatusCode -eq 200) {
            Write-Host ''
            Write-Host "FinAlly is running at $Url"
            if (-not $NoOpen) { Start-Process $Url }
            exit 0
        }
    } catch { }
    Write-Host -NoNewline '.'
    Start-Sleep -Seconds 1
}
Write-Host ''
Write-Error "FinAlly did not become healthy in 60s. Logs: docker logs $Container"
exit 1
