<#
.SYNOPSIS
  Unar local development on Windows (PowerShell 5.1+). Starts PostgreSQL in Docker, applies migrations,
  then runs the API with the inline worker and the Vite dev server in two new windows.

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File infra\dev.ps1            # first run installs dependencies
  powershell -ExecutionPolicy Bypass -File infra\dev.ps1 -SkipInstall
  powershell -ExecutionPolicy Bypass -File infra\dev.ps1 -DbPort 55433   # if port 5432 is already in use
#>
param([switch]$SkipInstall, [int]$DbPort = 5432)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$backend = Join-Path $root "backend"
$frontend = Join-Path $root "frontend"
$python = Join-Path $backend ".venv\Scripts\python.exe"

Write-Host "Unar (உணர்) local development" -ForegroundColor Cyan

# 1. PostgreSQL 16 in Docker (only the database is containerized in dev mode)
$env:UNAR_DB_PORT = "$DbPort"
if ($DbPort -ne 5432) {
  # Process environment overrides backend\.env, so migrations and the API use the chosen port.
  $env:DATABASE_URL = "postgresql+psycopg://unar:unar-local-only@localhost:$DbPort/unar"
}
docker compose -f (Join-Path $PSScriptRoot "docker-compose.yml") up -d db
if ($LASTEXITCODE -ne 0) { throw "Docker is not running. Start Docker Desktop and retry." }
Write-Host "Waiting for PostgreSQL..."
for ($i = 0; $i -lt 30; $i++) {
  docker compose -f (Join-Path $PSScriptRoot "docker-compose.yml") exec -T db pg_isready -U unar -d unar *> $null
  if ($LASTEXITCODE -eq 0) { break }
  Start-Sleep -Seconds 1
}

# 2. Backend environment
if (-not $SkipInstall) {
  if (-not (Test-Path $python)) { python -m venv (Join-Path $backend ".venv") }
  & $python -m pip install --disable-pip-version-check -q -r (Join-Path $backend "requirements.lock")
  Push-Location $frontend; npm ci --no-audit --no-fund; Pop-Location
}
if (-not (Test-Path (Join-Path $backend ".env"))) {
  Copy-Item (Join-Path $backend ".env.example") (Join-Path $backend ".env")
  Write-Host "Created backend\.env from .env.example (fixture AI, live AI disabled)."
}

# 3. Migrations (one-off, never on every API start)
Push-Location $backend
& $python -m alembic upgrade head
Pop-Location

# 4. API (with inline worker) and web dev server
$env:UNAR_INLINE_WORKER = "true"
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$backend'; `$env:UNAR_INLINE_WORKER='true'; if ('$($env:DATABASE_URL)') { `$env:DATABASE_URL='$($env:DATABASE_URL)' }; & '$python' -m uvicorn app.main:app --host 127.0.0.1 --port 8000"
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$frontend'; npm run dev"

Write-Host ""
Write-Host "Web:      http://localhost:5173" -ForegroundColor Green
Write-Host "API docs: http://localhost:8000/docs" -ForegroundColor Green
Write-Host "Stop: close the two windows, then: docker compose -f infra\docker-compose.yml stop db"
