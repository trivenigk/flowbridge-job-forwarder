# whatsapp-auth.ps1 — (re)authenticate the WhatsApp wa-service (Baileys).
#
# Wipes the old session, restarts wa-service, shows the pairing code (or QR),
# waits until the device is linked, then restarts the agent.
#
# Usage:
#   .\scripts\whatsapp-auth.ps1          # re-pair (clears wa-service/auth)
#   .\scripts\whatsapp-auth.ps1 -Keep    # keep existing auth; just show code/QR + wait
#
# Login mode is read from .env:
#   WA_PHONE_NUMBER set   -> pairing code (8 digits, typed on phone)
#   WA_PHONE_NUMBER empty -> QR (scan from `docker compose logs -f wa-service`)
param([switch]$Keep)
$ErrorActionPreference = 'Stop'

$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

if (-not (Get-Command docker -ErrorAction SilentlyContinue)) { Write-Host "ERROR: docker not found"; exit 1 }
& docker info *> $null
if ($LASTEXITCODE -ne 0) { Write-Host "ERROR: Docker daemon not running. Start Docker Desktop."; exit 1 }

$phone = ''
if (Test-Path .env) {
  $line = Select-String -Path .env -Pattern '^WA_PHONE_NUMBER=' | Select-Object -First 1
  if ($line) { $phone = ($line.Line -replace '^WA_PHONE_NUMBER=', '').Trim() }
}
$mode = if ($phone) { 'pairing' } else { 'qr' }
Write-Host "==> Login mode: $mode $phone"

Write-Host "==> Stopping wa-service..."
& docker compose stop wa-service *> $null

if (-not $Keep) {
  Write-Host "==> Clearing old session (wa-service/auth)..."
  if (Test-Path wa-service/auth) { Remove-Item -Recurse -Force wa-service/auth/* -ErrorAction SilentlyContinue }
}

Write-Host "==> Starting wa-service..."
& docker compose up -d wa-service *> $null

function Get-Health {
  & docker exec wa-service node -e "require('http').get('http://localhost:3000/health',r=>{let d='';r.on('data',c=>d+=c);r.on('end',()=>process.stdout.write(d))}).on('error',()=>process.exit(1))" 2>$null
}

if ($mode -eq 'pairing') {
  Write-Host "==> Waiting for pairing code..."
  $code = ''
  for ($i = 0; $i -lt 20; $i++) {
    $logs = (& docker compose logs wa-service 2>$null) -join "`n"
    $m = [regex]::Matches($logs, 'PAIRING CODE: ([A-Z0-9]+)')
    if ($m.Count -gt 0) { $code = $m[$m.Count - 1].Groups[1].Value; break }
    Start-Sleep 3
  }
  if (-not $code) { Write-Host "ERROR: no pairing code printed. Check: docker compose logs wa-service"; exit 1 }
  Write-Host ""
  Write-Host "  =============================================" -ForegroundColor Green
  Write-Host "    PAIRING CODE:  $code" -ForegroundColor Green
  Write-Host "  =============================================" -ForegroundColor Green
  Write-Host "  On phone ${phone}:  WhatsApp > Settings > Linked Devices >"
  Write-Host "  Link a Device > Link with phone number > enter the code."
  Write-Host ""
}
else {
  Write-Host "==> QR mode. In another window run:  docker compose logs -f wa-service"
  Write-Host "    Then: phone > WhatsApp > Linked Devices > Link a Device > scan the QR."
}

Write-Host "==> Waiting for login (up to ~3 min)..."
$ok = $false
for ($i = 0; $i -lt 36; $i++) {
  if ((Get-Health) -match '"loggedIn":true') { $ok = $true; break }
  Start-Sleep 5
}
if (-not $ok) { Write-Host "ERROR: not linked yet. Re-run this script, or watch: docker compose logs -f wa-service"; exit 1 }

Write-Host "==> Linked. Restarting agent..."
& docker compose restart job-forwarder *> $null
Write-Host "==> Done. WhatsApp authenticated." -ForegroundColor Green
Write-Host ("    Health: " + (Get-Health))
