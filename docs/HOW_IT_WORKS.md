# How FlowBridge Works — Operational Warnings

**Read before running.** FlowBridge is not a cloud service. It runs on YOUR machine. If your machine stops, it stops.

---

## ⚠️ Critical Requirements

FlowBridge needs these **running continuously** to work:

### 1. Docker Desktop Must Be Running

- **Windows/Mac:** Docker Desktop app must be open (tray icon)
- **Linux:** Docker daemon must be running (`systemctl status docker`)
- **If Docker stops → FlowBridge stops**

**Implication:** Don't quit Docker Desktop to save RAM. Don't reboot without restarting it.

### 2. Your Computer Must Be Awake

- **Laptop sleeping → container paused**
- **Laptop off → nothing happens**
- **Laptop hibernating → network dies**

**Options:**
- Leave laptop plugged in, screen off, don't sleep
- Or run FlowBridge on a desktop / home server / VPS
- Or accept gaps (runs when you're at computer)

### 3. Internet Connection Required

- **Gmail API calls** — to scan emails
- **Google Sheets API** — to queue + mark sent
- **WhatsApp (via wa-service / Baileys)** — to send messages
- **All three must reach the internet**

**If offline:**
- Agent retries 3x with backoff
- After 3 failures: skips cycle, tries again next hour
- Won't lose data — Sheet state preserved

### 4. Google Account Access Must Stay Valid

- OAuth token (`setup/token.json`) refreshes automatically
- **Token expires if:**
  - You revoke access at myaccount.google.com/permissions
  - Google Cloud project is deleted
  - OAuth consent screen app is suspended
  - Password changed + 2FA triggered re-consent

**If token breaks:** Delete `setup/token.json`, restart — browser opens for re-auth.

### 5. WhatsApp Session Must Stay Linked

- First-time pairing code (or QR) links your phone as a "Linked Device"
- Session persists in the `wa-service/auth/` volume
- **Session breaks if:**
  - You unlink manually (Phone → Settings → Linked Devices)
  - Phone disconnects from WhatsApp for 14+ days (Meta policy)
  - You log out from phone
  - WhatsApp detects automation and forces re-login

**If session breaks:** re-pair (see [TROUBLESHOOTING.md → WhatsApp Re-Authentication](TROUBLESHOOTING.md)):
```bash
docker compose stop wa-service && rm -rf wa-service/auth/* && docker compose up -d wa-service
docker compose logs wa-service | grep "PAIRING CODE"   # enter on phone
docker compose restart job-forwarder
```

### 6. Google Sheet Must Exist and Be Accessible

- **Don't delete the Sheet** — FlowBridge loses its queue
- **Don't rename tabs** from `Queue` or `Recipients` — lookups break
- **Don't change column order** in Queue tab — data goes wrong column
- **Don't remove your own access** to the Sheet

---

## ⚠️ What Happens When...

| Scenario | Effect |
|----------|--------|
| Laptop sleeps mid-cycle | Cycle pauses, resumes on wake |
| Wi-Fi drops | Retries 3x, skips if still down, next cycle retries |
| Docker Desktop quit | Container stops, no more sends until restart |
| WhatsApp socket drops | Baileys auto-reconnects in seconds |
| WhatsApp phone dies 14+ days | Session expires, needs re-pair (code/QR in logs) |
| OAuth token expires | Auto-refresh, no action needed |
| OAuth consent revoked | Delete token.json, restart, re-authorize |
| Sheet deleted | FATAL — recreate Sheet + re-init |
| Gmail quota exceeded | Unlikely (1B queries/day free), waits next quota window |
| WhatsApp rate-limits you | Temporary — slow down interval |
| WhatsApp bans your number | 24-48hr cooldown usually — stop bot immediately |

---

## ⚠️ Resource Usage

Running 24/7 on your machine:

| Resource | Usage | Impact |
|----------|-------|--------|
| RAM | ~80–150 MB (both containers) | Light — no Chrome |
| CPU | ~1% idle, brief spike when sending | Mostly idle between cycles |
| Disk | ~400 MB images + small auth volume | One-time |
| Network | ~10 MB/hour | Negligible |
| Battery | Low drain (no browser) | Still keep laptop plugged in for 24/7 |

---

## ⚠️ Long-Term Considerations

### Google Cloud Project

- **Don't delete** the `flowbridge` Cloud project
- OAuth client stays valid indefinitely
- Free tier quotas are massive — you won't hit them

### OAuth Consent Screen

- App stays in "Testing" mode = **max 100 users** (no concern for personal use)
- After 6 months in Testing, Google may email verification reminder
- You can ignore it for personal use

### WhatsApp "Linked Device" Expiration

Per Meta policy:
- If your phone doesn't open WhatsApp for **14 consecutive days**, linked devices disconnect
- Solution: open WhatsApp on your phone at least once every 2 weeks

### wa-service / Baileys Updates

- Baileys version is pinned in `wa-service/package.json`
- If WhatsApp protocol changes break sends, bump Baileys and rebuild:
  `docker compose build --no-cache wa-service && docker compose up -d wa-service`

---

## ⚠️ Multi-User Caution

**Each user = separate FlowBridge instance.**

- Do NOT share OAuth tokens
- Do NOT share `wa-service/auth/` (WhatsApp session keys)
- Do NOT share the Sheet (unless trusted co-owner)

Each person should run their own container with their own credentials.

---

## ⚠️ Production / Always-On Setup

If you want 24/7 without your laptop:

### Option A: Home Server / Raspberry Pi
- Runs 24/7, no sleep
- Uses ~5W power
- Setup same as laptop

### Option B: Cloud VPS
- DigitalOcean, Hetzner, Linode: $5-10/mo
- Always on, always connected
- `wa-service/auth/` persists in cloud volume
- Pair once via the code in `docker compose logs wa-service` (no VNC needed)

### Option C: Home Desktop
- Leave it on
- Configure Windows/Mac to not sleep
- Cheapest if you already have one running

---

## ⚠️ Final Reality Check

FlowBridge is **personal automation**, not enterprise infrastructure.

**Good fit:**
- Personal use, low volume
- Small community, with consent
- Learning project
- Zero-cost automation

**Bad fit:**
- Mission-critical delivery (use paid APIs)
- High volume (thousands/day)
- Commercial product (use official WhatsApp Business API)
- Anywhere WhatsApp account ban = disaster

---

**Next:** [PREREQUISITES.md](PREREQUISITES.md) | [QUICKSTART.md](QUICKSTART.md)
