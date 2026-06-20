# Prerequisites — What You Need Before Starting

**Read this first.** Everything in this list is free.

## 1. Hardware

| Need | Minimum | Why |
|------|---------|-----|
| Computer | Any Windows/Mac/Linux | Runs Docker |
| RAM | 2 GB free | Two small containers, no Chrome |
| Disk | 5 GB free | Docker image + data |
| Internet | Always on | WhatsApp (wa-service) + Gmail poll |
| Phone | With WhatsApp installed | Link once via pairing code (or QR in logs) |

## 2. Accounts (Free)

| Account | Purpose | Link |
|---------|---------|------|
| Google (Gmail) | Source of job emails | https://mail.google.com |
| Google Cloud | OAuth for Sheets+Gmail API | https://console.cloud.google.com |
| WhatsApp | Your phone already has it | — |
| GitHub (optional) | Clone repo | https://github.com |

## 3. Software to Install

### Windows
| Tool | Purpose | Download |
|------|---------|----------|
| **Docker Desktop** | Runs container | https://www.docker.com/products/docker-desktop/ |
| **Git** | Clone repo | https://git-scm.com/download/win |
| PowerShell | Already built-in | — |

### macOS
| Tool | Purpose | Install Command |
|------|---------|-----------------|
| **Docker Desktop** | Runs container | Download from Docker website |
| **Git** | Clone repo | `brew install git` or Xcode CLT |

### Linux
| Tool | Purpose | Install Command |
|------|---------|-----------------|
| **Docker** | Runs container | `curl -fsSL https://get.docker.com \| sudo sh` |
| **Git** | Clone repo | `sudo apt install git` |

## 4. What You'll Create During Setup

These get created as you go — **don't need beforehand**:

- Google Sheet (empty, 2 tabs: Queue + Groups)
- Google Cloud Project (free tier)
- OAuth 2.0 Desktop client (`credentials.json`)
- `.env` file (config)
- `wa-service/auth` (WhatsApp session keys)

## 5. Important Warnings Before You Start

### ⚠️ WhatsApp Terms of Service

FlowBridge uses **Baileys** (an unofficial WhatsApp protocol client) — not WhatsApp's paid Business API.

**Risks you accept:**
- WhatsApp could detect automation and **ban your number**
- No official support from WhatsApp
- Message limits unclear (go slow)
- Violates WhatsApp ToS technically (enforcement rare but real)

**Mitigation built-in:**
- Low volume (1 combined message per hour max)
- Human-like delays between sends
- Uses your real linked WhatsApp session (not the official API)
- Deduplication prevents repeat sends

**Recommendation:** Use a secondary WhatsApp number if you are worried.

### ⚠️ Google Account Access

FlowBridge reads **your own Gmail** and writes to **your own Sheet**. Uses OAuth — never stores password.

**What FlowBridge can do:**
- Read Gmail messages matching search query
- Mark emails as read
- Read/write to your Google Sheet

**What FlowBridge cannot do:**
- Send emails
- Delete emails
- Access other Google services
- Share data externally

**Revoke anytime:** https://myaccount.google.com/permissions

### ⚠️ Privacy

- **No telemetry.** FlowBridge does not phone home.
- **No external servers.** Everything runs on your machine.
- **No data sharing.** Your emails stay in your Docker container.
- **Self-hosted.** You control everything.

### ⚠️ Group Consent

**Get permission before adding to group.** Group members should know a bot is posting. We learned this the hard way — see USE_CASES.md.

## 6. Time Estimate

| Step | Time |
|------|------|
| Install Docker + Git | 10–15 min |
| Create Google Cloud OAuth client | 5–10 min |
| Create Google Sheet | 2 min |
| Run setup script | 3 min |
| Link WhatsApp (pairing code) | 1 min |
| **Total first-time setup** | **~25 min** |

## 7. Skill Level

**None required.** If you can:
- Download files
- Paste commands into terminal
- Follow numbered steps

You can run FlowBridge. No coding needed for basic use.

**Next:** [QUICKSTART.md](QUICKSTART.md)
