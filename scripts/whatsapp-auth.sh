#!/usr/bin/env bash
#
# whatsapp-auth.sh — (re)authenticate the WhatsApp wa-service (Baileys).
#
# Wipes the old session, restarts wa-service, shows the pairing code (or QR),
# waits until the device is linked, then restarts the agent.
#
# Usage:
#   ./scripts/whatsapp-auth.sh          # re-pair (clears wa-service/auth)
#   ./scripts/whatsapp-auth.sh --keep   # keep existing auth; just show code/QR + wait
#
# Login mode is read from .env:
#   WA_PHONE_NUMBER set   -> pairing code (8 digits, typed on phone)
#   WA_PHONE_NUMBER empty -> QR (scan from `docker compose logs -f wa-service`)
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

WIPE=1
[ "${1:-}" = "--keep" ] && WIPE=0

command -v docker >/dev/null || { echo "ERROR: docker not found"; exit 1; }
docker info >/dev/null 2>&1 || { echo "ERROR: Docker daemon not running. Start Docker Desktop."; exit 1; }

PHONE="$(grep -E '^WA_PHONE_NUMBER=' .env 2>/dev/null | cut -d= -f2- | tr -d ' \r' || true)"
if [ -n "$PHONE" ]; then MODE="pairing"; else MODE="qr"; fi
echo "==> Login mode: $MODE${PHONE:+ ($PHONE)}"

echo "==> Stopping wa-service..."
docker compose stop wa-service >/dev/null 2>&1 || true

if [ "$WIPE" = "1" ]; then
  echo "==> Clearing old session (wa-service/auth)..."
  rm -rf wa-service/auth/* 2>/dev/null || true
fi

echo "==> Starting wa-service..."
docker compose up -d wa-service >/dev/null

health() {
  docker exec wa-service node -e \
    "require('http').get('http://localhost:3000/health',r=>{let d='';r.on('data',c=>d+=c);r.on('end',()=>process.stdout.write(d))}).on('error',()=>process.exit(1))" \
    2>/dev/null || echo "{}"
}

if [ "$MODE" = "pairing" ]; then
  echo "==> Waiting for pairing code..."
  CODE=""
  for _ in $(seq 1 20); do
    CODE="$(docker compose logs wa-service 2>/dev/null | grep -oE 'PAIRING CODE: [A-Z0-9]+' | tail -1 | awk '{print $3}')"
    [ -n "$CODE" ] && break
    sleep 3
  done
  if [ -z "$CODE" ]; then
    echo "ERROR: no pairing code printed. Check: docker compose logs wa-service"
    exit 1
  fi
  echo ""
  echo "  ============================================="
  echo "    PAIRING CODE:  $CODE"
  echo "  ============================================="
  echo "  On phone $PHONE:  WhatsApp > Settings > Linked Devices >"
  echo "  Link a Device > Link with phone number > enter the code."
  echo ""
else
  echo "==> QR mode. In another terminal run:  docker compose logs -f wa-service"
  echo "    Then: phone > WhatsApp > Linked Devices > Link a Device > scan the QR."
fi

echo "==> Waiting for login (up to ~3 min)..."
OK=0
for _ in $(seq 1 36); do
  if health | grep -q '"loggedIn":true'; then OK=1; break; fi
  sleep 5
done

if [ "$OK" != "1" ]; then
  echo "ERROR: not linked yet. Re-run this script, or watch: docker compose logs -f wa-service"
  exit 1
fi

echo "==> Linked. Restarting agent..."
docker compose restart job-forwarder >/dev/null
echo "==> Done. WhatsApp authenticated."
echo -n "    Health: "; health; echo ""
