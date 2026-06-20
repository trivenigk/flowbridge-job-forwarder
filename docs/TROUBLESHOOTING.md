# Troubleshooting — Common Issues and Fixes

If your issue isn't here, open a GitHub issue.

---

## Docker Won't Start

| Error | Fix |
|-------|-----|
| `docker: command not found` | Install Docker Desktop, reboot |
| `Cannot connect to Docker daemon` | Start Docker Desktop (tray icon) |
| `permission denied` (Linux) | `sudo usermod -aG docker $USER` then logout/login |

---

## WhatsApp (wa-service / Baileys)

> WhatsApp sending runs in a separate lightweight container **`wa-service`**
> (Node + Baileys, no browser). The old Selenium/Chrome path is retired and kept
> only as a fallback in `agent/whatsapp_selenium.py`.

### Check status first

```bash
docker compose ps      # are both wa-service + job-forwarder Up?
docker exec wa-service node -e "require('http').get('http://localhost:3000/health',r=>{let d='';r.on('data',c=>d+=c);r.on('end',()=>console.log(d))})"
```
Healthy looks like: `{"ready":true,"loggedIn":true,"groups":149,"qrPending":false}`

| Health field | Meaning if not true |
|--------------|---------------------|
| `loggedIn:false` | Device not linked — re-authenticate (below) |
| `ready:false` | Connecting / mid-reconnect — wait, watch logs |
| `groups:0` | Logged in but group list not fetched yet — wait or restart |

### Symptom: agent log shows "wa-service not ready within 900s — exiting"

`job-forwarder` waits for `wa-service` to be logged in. If wa-service isn't
paired, the agent times out and restarts. Fix = re-authenticate wa-service
(below), then `docker compose restart job-forwarder`.

---

## WhatsApp Re-Authentication (re-pair the device)

`wa-service` links to your phone as a **companion device**. Session keys live in
the `wa-service/auth/` volume and persist across restarts — you normally never
re-auth.

### When re-auth is needed
- `health` shows `loggedIn:false`, or logs show **"LOGGED OUT — delete the auth volume and re-pair"**
- You unlinked the device from the phone (WhatsApp > Linked Devices)
- Phone offline > ~14 days (WhatsApp expires idle linked devices)
- You wiped / lost `wa-service/auth/`

### How to re-authenticate

**Easiest — run the helper script** (does every step below automatically: stop,
wipe, restart, show code, wait for login, restart agent):
```bash
./scripts/whatsapp-auth.sh           # macOS / Linux / Git Bash
.\scripts\whatsapp-auth.ps1          # Windows PowerShell
#   add --keep / -Keep to NOT wipe the existing session
```

Or do it manually. Login mode is chosen by `WA_PHONE_NUMBER` in `.env`: **set** =
pairing code (no scanning), **empty** = QR.

```bash
cd job-forwarder

# 1. Stop the WhatsApp service
docker compose stop wa-service

# 2. Clear the dead session keys
rm -rf wa-service/auth/*

# 3. Start it fresh
docker compose up -d wa-service
```

**Pairing-code mode** (`WA_PHONE_NUMBER=+1...` set in `.env`):
```bash
# 4. Read the 8-digit code (prints a few seconds after start)
docker compose logs wa-service | grep "PAIRING CODE"
```
On the phone whose number is in `WA_PHONE_NUMBER`:
WhatsApp → **Settings → Linked Devices → Link a Device → Link with phone number**
→ enter the code (within ~2 min). If it expires: `docker compose restart wa-service` for a new one.

**QR mode** (`WA_PHONE_NUMBER` empty):
```bash
# 4. Watch the live QR (refreshes every ~20s)
docker compose logs -f wa-service
```
Phone → **Linked Devices → Link a Device** → scan the ASCII QR.

```bash
# 5. Confirm it linked
docker exec wa-service node -e "require('http').get('http://localhost:3000/health',r=>{let d='';r.on('data',c=>d+=c);r.on('end',()=>console.log(d))})"
# -> "loggedIn":true, "ready":true

# 6. Restart the agent so it picks up the ready service
docker compose restart job-forwarder
```

### "Couldn't link new device"
- **Device limit:** WhatsApp allows ~4 linked devices. Phone → Linked Devices →
  remove old/stale entries, then retry.
- **Code expired:** enter within ~2 min; regenerate with `docker compose restart wa-service`.
- **Custom device name rejected:** the service uses a standard fingerprint
  (`Browsers.macOS("Safari")` in `wa-service/index.js`). If you changed it, revert.

---

## OAuth / Google Errors

### "Access denied" when authorizing

**Cause:** Your email not added as test user

Fix:
1. https://console.cloud.google.com → APIs & Services → OAuth consent screen
2. Scroll to Test users
3. Add your email

### "Gmail API has not been used"

**Cause:** Gmail API not enabled

Fix: Console → APIs & Services → Library → search "Gmail API" → Enable

### Token keeps expiring

```bash
rm setup/token.json
docker compose restart
# Re-authorize via browser popup
```

### "Scope has changed" error

**Cause:** Added new OAuth scopes after first auth

Fix:
```bash
rm setup/token.json
docker compose restart
# Re-authorize with new scopes
```

---

## Sheet Errors

### "WorksheetNotFound: Queue"

**Cause:** Tab named wrong

Fix: Rename your sheet tab to exactly **Queue** (case-sensitive)

### "APIError: PERMISSION_DENIED"

**Cause:** OAuth doesn't have Sheets access

Fix:
```bash
rm setup/token.json
docker compose restart
# Re-authorize
```

### Rows not being picked up

Check:
- Status column = exactly `PENDING` (all caps)
- Subject is not empty
- Previously sent? Check if DedupGuard marked it `DUPLICATE`

---

## Gmail Ingestion Issues

### No emails being picked up

Check your search query matches:
```bash
# Edit agent/config.py GMAIL_SEARCH_QUERY
# Test your query in Gmail search bar first
```

Too narrow? Remove `is:unread` or broaden keywords.

### Webinar/newsletter emails slipping through

Add to skip list in `agent/gmail_ingest.py`:
```python
skip_senders = [..., "yournewsender.com"]
skip_subjects = [..., "your unwanted phrase"]
```

Rebuild: `docker compose up -d --build`

---

## WhatsApp Delivery Issues

### Messages return ok:true but don't arrive

`ok:true` only means WhatsApp **accepted** the message, not that it was
delivered. Check the **delivery status** in the logs (the ground truth):

```bash
docker compose logs wa-service | grep "delivery status"
# status: 1=pending  2=reached server  3=delivered  4=read
```

- **Stuck at 1/2, never 3:** recipient session not established. Common right
  after a fresh re-pair — the first messages need the device to warm up
  (prekeys/sessions). Wait ~30s and retry; make sure the primary phone has been
  online at least once since pairing.
- **No status + "number NOT on WhatsApp" in logs:** the number isn't a WhatsApp
  user or is wrongly formatted. Use full international format with country code.

### Wrong / not-found group or recipient

Names must match exactly. List what the service can resolve:
```bash
docker exec wa-service node -e "require('http').get('http://localhost:3000/groups',r=>{let d='';r.on('data',c=>d+=c);r.on('end',()=>console.log(d))})"
```
- The bot's phone number must be a **member** of the target group.
- Update names in the Sheet **Recipients** tab to match exactly (case + spaces +
  punctuation). Individuals use full phone numbers with country code.

### Emoji / Unicode
Handled natively by Node — no special handling needed (the old Selenium
clipboard-paste workaround is gone).

---

## Network / Connectivity

### "Failed to fetch jobs from Google Sheet"

**Cause 1:** Laptop slept, Docker network broke

Fix: Agent auto-retries 3x with backoff. Usually self-heals next cycle.

**Cause 2:** Docker Desktop network issue

Fix:
```bash
docker compose down
docker network prune -f
docker compose up -d
```

**Cause 3:** Corporate proxy/firewall blocking Google APIs

Fix: Use a different network or configure Docker proxy settings.

---

## Disk Space

### Docker eating disk

```bash
# Check
docker system df

# Clean unused
docker system prune -a --volumes
```

On Windows, compact the WSL2 VHDX:
```powershell
# Close Docker Desktop first
wsl --shutdown
# Then use Optimize-VHD (requires Hyper-V feature) or DiskPart
```

---

## WhatsApp Session Banned

**If your WhatsApp account gets banned:**

1. **Don't panic** — usually temporary (24-48 hrs)
2. **Stop FlowBridge immediately:** `docker compose down`
3. **Switch to less-aggressive settings:**
   - Increase `CHECK_INTERVAL_SECONDS` (e.g. 7200 = 2 hours)
   - Reduce `GMAIL_MAX_RESULTS`
4. **Consider using a secondary number**
5. **Ask group consent before resuming**

---

## Still Stuck?

1. Check logs: `docker compose logs --tail 100`
2. Search existing issues: https://github.com/trivenigk/flowbridge-job-forwarder/issues
3. Open a new issue with:
   - OS + Docker version
   - Full error log
   - What you tried
