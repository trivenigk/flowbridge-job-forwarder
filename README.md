# FlowBridge — Job Forwarder

**Zero-cost automated pipeline that forwards job postings from Gmail to WhatsApp groups using a lightweight WhatsApp client (Baileys) in Docker.**

*Built on the FlowBridge framework — a generalized email-to-messaging automation system.*

No APIs to pay for. No manual copy-paste. No screen blocking. Just Docker + a Google Sheet.

---

## 🛡️ Legal Notice

**Use at your own risk.** FlowBridge is provided **AS IS** with **no warranty** and **no liability** of any kind. You alone are responsible for installing, deploying, operating, and complying with all applicable laws and third-party Terms of Service (including WhatsApp / Meta, which may prohibit automation and may ban your account). The author has no obligation to support, maintain, or fix the Software. By using FlowBridge in any way, you accept full responsibility for all consequences.

**Read full terms before use:** [DISCLAIMER.md](DISCLAIMER.md) · [LICENSE](LICENSE) · [SECURITY.md](SECURITY.md)

---

## ⚠️ Before You Install — Know This

FlowBridge runs **on YOUR machine**, not in the cloud. For it to keep working:

- 🖥️ **Docker Desktop must stay running** — close it, bot stops
- 🔌 **Computer must stay awake + online** — sleep/wifi-drop = pause
- 🔐 **Google account must stay authorized** — revoke = bot breaks
- 📱 **WhatsApp phone must open once per 14 days** — Meta policy
- 📊 **Google Sheet must exist** — delete it = lose queue
- ⚡ **Unofficial WhatsApp automation (Baileys)** — account ban risk exists
- 👥 **Get group consent before adding bot** — people treat it as spam

**Full details:** [HOW_IT_WORKS.md](docs/HOW_IT_WORKS.md) — read before install

---

## Features

- **Zero cost** — Uses only free-tier Google APIs, open-source tools, and Docker
- **Fully containerized** — Two small Docker services, no browser or screen needed
- **Smart deduplication** — Never sends the same job twice (subject-line matching)
- **Batch messaging** — Combines all jobs into one clean message per group
- **Dynamic groups** — Add/remove WhatsApp groups via a Google Sheet tab (no restart)
- **Emoji-rich formatting** — Structured alerts with headers, contact info, disclaimer
- **Auto-retry** — Failed sends retry up to 3 times across poll cycles
- **Self-healing** — WhatsApp socket auto-reconnects; linked session persists without re-auth

## Architecture

```
Gmail Inbox --> Google Sheet (Queue) --> job-forwarder --> wa-service --> WhatsApp
                     |                    (Python agent)   (Baileys,     Groups +
               Recipients Tab                              no browser)   Individuals
            (dynamic config)
```

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the full system design.

## Quick Start — One-Command Setup

**Windows (PowerShell):**
```powershell
git clone https://github.com/trivenigk/flowbridge-job-forwarder.git
cd flowbridge-job-forwarder
.\scripts\setup-windows.ps1
```

**macOS / Linux:**
```bash
git clone https://github.com/trivenigk/flowbridge-job-forwarder.git
cd flowbridge-job-forwarder
bash scripts/setup-macos.sh   # or setup-linux.sh
```

The script handles Docker build, `.env` creation, folder setup, and starts the container.

**Need details?** See full docs below ↓

## Google Sheet Structure

### Queue Tab

| Column | Purpose |
|--------|---------|
| A: ID | Unique timestamp-based ID |
| B: Status | PENDING / SENT / FAILED / DUPLICATE |
| C: Subject | Job title |
| D: Body | Full description |
| E: Company | Company name |
| F: Source | Recruiter email/contact |
| G: DateReceived | When the email arrived |
| H: DateSent | When forwarded (auto-filled) |
| I: RetryCount | Send attempt counter |

### Groups Tab

| Column | Purpose |
|--------|---------|
| A: GroupName | WhatsApp group name (exact match) |

Add or remove groups anytime — changes take effect on the next poll cycle.

## Message Format

```
*3 Job Alert(s) - April 14, 2026*

[clipboard] *Job Alert*
[building] *Company:* Google (via Recruiter)
[pin] *Senior Data Engineer - Remote*

Full job description with requirements...

Contact: recruiter@example.com | 555-0123

[email] Source: recruiter@example.com
[calendar] 2026-04-14 12:00:00

[warning] Disclaimer: If interested, please reach out
to the contact provided above. Do not contact me
regarding this posting.

========================================

[next job...]
```

## Commands

```bash
docker compose up -d          # Start
docker compose down            # Stop
docker compose logs -f         # Watch logs
docker compose restart         # Restart
```

## Documentation

### Getting Started (Read in Order)
| Document | Time | Description |
|----------|------|-------------|
| [HOW_IT_WORKS.md](docs/HOW_IT_WORKS.md) | 5 min | **Operational warnings — read first** |
| [PREREQUISITES.md](docs/PREREQUISITES.md) | 5 min | Hardware, accounts, software, warnings |
| [QUICKSTART.md](docs/QUICKSTART.md) | 25 min | Step-by-step beginner-friendly setup |
| [GOOGLE_CLOUD_SETUP.md](docs/GOOGLE_CLOUD_SETUP.md) | 10 min | OAuth walkthrough with visual guides |

### Reference
| Document | Description |
|----------|-------------|
| [TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md) | Common errors and fixes |
| [USE_CASES.md](docs/USE_CASES.md) | Beyond jobs — sales, alerts, research, more |
| [FAQ.md](docs/FAQ.md) | Safety, privacy, technical, cost questions |
| [ARCHITECTURE.md](docs/ARCHITECTURE.md) | System design, data flow, components |
| [CONTRIBUTING.md](CONTRIBUTING.md) | How to contribute |
| [PAPER.md](docs/PAPER.md) | Academic paper with AI vs rule-based analysis |

## FlowBridge Subsystems

| Name | What it does |
|------|-------------|
| **DedupGuard** | Multi-signal deduplication — sender fingerprint + body similarity + ID matching. Zero duplicates. |
| **WABridge** | Lightweight Baileys sidecar — talks WhatsApp's protocol directly (no browser), native emoji, delivery-ack tracking |
| **SessionHeal** | Auto-reconnecting WhatsApp socket — survives drops; linked session persists in a volume without re-auth |
| **SheetConfig** | Spreadsheet-as-configuration — manage groups via Google Sheet tab, no restart needed |
| **BatchForge** | Batch message combiner — N jobs in 1 message, reducing group noise |

## Tech Stack

| Component | Technology | Cost |
|-----------|-----------|------|
| Agent language | Python 3.11 | Free |
| WhatsApp client | Node 20 + Baileys (no browser) | Free |
| Container | Docker + Docker Compose | Free |
| Queue/Config | Google Sheets API | Free |
| Auth | OAuth 2.0 | Free |

**Total: $0/month**

## License & Disclaimer

MIT License. See [LICENSE](LICENSE).

**Use at your own risk.** No warranty, no liability, no support obligation. See full [DISCLAIMER.md](DISCLAIMER.md) before using.

## Author

**Triveni Ganta** — [LinkedIn](https://www.linkedin.com/in/trivenigk/) | [GitHub](https://github.com/trivenigk)

**Paper:** [![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.19638039.svg)](https://doi.org/10.5281/zenodo.19638039)

If you use FlowBridge in your work, please cite:
```
Ganta, T. (2026). FlowBridge: A Zero-Cost Generalized Framework for Cross-Platform
Email-to-Messaging Automation Using Browser Automation in Containerized Virtual
Display Environments. Zenodo. https://doi.org/10.5281/zenodo.19638039
```
