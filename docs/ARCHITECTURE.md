# FlowBridge — System Architecture

## Overview

Job Forwarder is a zero-cost, containerized pipeline that monitors Gmail for job
postings, deduplicates them, and forwards structured alerts to WhatsApp groups
and individuals. WhatsApp delivery uses **Baileys** — a lightweight client that
speaks WhatsApp's protocol directly over a WebSocket, with no browser.

## System Diagram

```
+-------------------+      +-------------------------+      +---------------------+
|   Gmail Inbox     +----->+  Google Sheet           +----->+  WhatsApp           |
|                   |      |  (Queue + Recipients)   |      |  Groups + Individuals|
+-------------------+      +-----------+-------------+      +----------+----------+
                                       |                                ^
            +--------------------------+------------+                   |
            |                                       |                   | WebSocket
   +--------v---------+                   +---------v--------+          | (Baileys)
   |  Queue Tab       |                   |  Recipients Tab  |          |
   | ID | Status      |                   | Name | Type      |     +----+---------+
   | Subject | Body   |                   | Keywords | Active |     | wa-service   |
   | Company | Source |                   +------------------+     | (Node +      |
   | DateRecv/Sent    |                                            |  Baileys)    |
   | RetryCount       |                                            | HTTP /send   |
   +--------+---------+                                            | /health      |
            |                                                      +----+---------+
   +--------v-----------------------+                                   ^
   |  job-forwarder (Python, Docker)|                                   |
   |  - gmail_ingest.py  (Gmail API)|                                   |
   |  - sheets.py        (Sheets API)|        HTTP POST /send           |
   |  - whatsapp.py  (HTTP client) --+----------------------------------+
   |  - main.py      (poll loop)    |
   +--------------------------------+
```

## Component Details

### 1. Email Source (Gmail)
- Job emails arrive from recruiters, LinkedIn InMail, job boards
- Scanned via Gmail API using OAuth 2.0 user credentials (no API cost)

### 2. Google Sheet (Queue + Recipients)
- **Queue tab**: 9-column job queue (ID, Status, Subject, Body, Company, Source, DateReceived, DateSent, RetryCount)
- **Recipients tab**: per-recipient config — Name, Type (`group`/`individual`), Keywords (optional filter), Active (`Y`/`N`). A legacy single-column **Groups tab** is still read as a fallback.
- Acts as both message queue and configuration store. Zero cost.

### 3. job-forwarder (Python, Docker)
- Polls the Queue tab on an interval (`CHECK_INTERVAL_SECONDS`)
- Ingests new job emails from Gmail into the Queue
- Multi-signal deduplication (ID + subject/sender fingerprint + body similarity)
- Per recipient: filters jobs by keywords, batches them, and sends via HTTP to `wa-service`
- Marks rows `SENT` / `FAILED` (auto-retry up to 3×)

### 4. wa-service (Node + Baileys, Docker)
- Talks WhatsApp's protocol directly over a WebSocket — **no browser, no Xvfb, no VNC**
- Linked as a **companion device** of the user's phone (QR or pairing code)
- Session keys persist in the `wa-service/auth/` volume → survives restarts
- HTTP API the agent calls:
  - `GET /health` → `{ ready, loggedIn, groups, qrPending }`
  - `POST /send { to, message }` → resolves group **name → JID** (or verifies a phone via `onWhatsApp`), sends, returns `{ ok, jid, id }`
  - `GET /groups` → resolvable group names (debugging)
- Logs **delivery acks** (1 pending → 2 server → 3 delivered → 4 read)

## Data Flow

1. Job email arrives in Gmail
2. `gmail_ingest` extracts content, appends to Queue tab as `PENDING`
3. Agent polls the Queue tab each cycle
4. Dedup engine compares against `SENT` rows; duplicates marked `DUPLICATE`
5. Recipients tab read dynamically (add/remove without restart)
6. Per recipient, matching jobs are batched and formatted with emoji headers
7. Agent `POST`s each message to `wa-service /send`
8. `wa-service` resolves the JID and sends over the WhatsApp WebSocket
9. Successful sends marked `SENT` with timestamp; failures marked `FAILED` with retry counter
10. Delivery acks logged by `wa-service` for verification

## Key Design Decisions

| Decision | Rationale |
|----------|-----------|
| Google Sheet as queue | Zero cost, editable, auditable, no database |
| Sheet-based recipient config | Non-technical users add/remove recipients + keywords |
| Baileys instead of Selenium/Chrome | ~50 MB vs Chrome+Xvfb+VNC at 150%+ CPU; survives WhatsApp UI changes; pairing-code login |
| Sidecar split (Python ↔ Node) | Keep the Python pipeline; isolate WhatsApp in a small reusable HTTP service |
| Native Unicode (Node) | No ChromeDriver BMP limit — emoji "just work", no clipboard hack |
| Auth volume (`wa-service/auth/`) | WhatsApp session survives container restarts without re-pairing |
| Subject + body dedup | Simple, effective, covers 95%+ of duplicates |
| Combined batch messages | 1 message per recipient instead of N, reduces noise |
| OAuth 2.0 over service account | Works when org blocks SA key creation |

## Security Considerations

- OAuth tokens stored in a mounted volume (`setup/`), not baked into the image
- `credentials.json` / `token.json` excluded from git via `.gitignore`
- **`wa-service/auth/` holds WhatsApp session keys** — full send/read access to the linked account. Keep the volume private; never commit it (gitignored).
- No VNC / open ports required for WhatsApp anymore (pairing via logs)

## Legacy

The original Selenium/Chrome + Xvfb/VNC sender is retired but kept for rollback
in `agent/whatsapp_selenium.py` (and the Chrome stack remains in the
`job-forwarder` image). To revert, restore that `WhatsAppSender` into
`agent/whatsapp.py` and re-enable the Chrome/VNC services.
