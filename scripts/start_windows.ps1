# Start FinAlly in Docker (Windows PowerShell). Idempotent.
# Usage: .\scripts\start_windows.ps1 [-Build] [-NoOpen]
param(
    [switch]$Build,
    [switch]$NoOpen
)
# Not "Stop": Windows PowerShell 5.1 turns any stderr output of a native command (docker
# prints warnings there) into a terminating error. Exit codes are checked explicitly instead.
$ErrorActionPreference = "Continue"

function Fail([string]$Message) {
    Write-Host "ERROR: $Message" -ForegroundColor Red
    exit 1
}

$Image = "finally"
$Container = "finally"
$Volume = "finally-data"
$Port = 8000
$Url = "http://localhost:$Port"

$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    Fail "Docker is not installed or not on PATH."
}
docker info *> $null
if ($LASTEXITCODE -ne 0) { Fail "Docker is not running. Start Docker Desktop and retry." }

if (-not (Test-Path ".env")) {
    Copy-Item ".env.example" ".env"
    Write-Host "Created .env from .env.example."
    Write-Warning "Chat stays in its degraded mode until OPENROUTER_API_KEY is set in .env (or set LLM_MOCK=true)."
}

docker image inspect $Image *> $null
if ($Build -or $LASTEXITCODE -ne 0) {
    Write-Host "Building image '$Image'..."
    docker build -t $Image .
    if ($LASTEXITCODE -ne 0) { Fail "docker build failed." }
}

# Replace any existing container (running or stopped); the volume keeps the data.
docker container inspect $Container *> $null
if ($LASTEXITCODE -eq 0) { docker rm -f $Container | Out-Null }

docker run -d --name $Container `
    -v "${Volume}:/app/db" `
    -p "127.0.0.1:${Port}:8000" `
    --env-file .env `
    $Image | Out-Null
if ($LASTEXITCODE -ne 0) { Fail "docker run failed." }

Write-Host -NoNewline "Waiting for FinAlly to start"
for ($i = 0; $i -lt 30; $i++) {
    try {
        $r = Invoke-WebRequest -UseBasicParsing -Uri "http://127.0.0.1:$Port/api/health" -TimeoutSec 2
        if ($r.StatusCode -eq 200) { Write-Host " ready."; break }
    } catch { }
    Write-Host -NoNewline "."
    Start-Sleep -Seconds 1
}

Write-Host "FinAlly is running at $Url"
if (-not $NoOpen) { Start-Process $Url }
