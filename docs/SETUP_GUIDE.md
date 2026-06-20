# Job Forwarder — Detailed Setup Guide

## Prerequisites

- Docker Desktop installed ([download](https://www.docker.com/products/docker-desktop/))
- A Google account (Gmail)
- A phone with WhatsApp installed

That's it — just Docker and your phone. No VNC viewer or browser needed.

## Step 1: Clone the Repository

```bash
git clone https://github.com/trivenigk/job-forwarder.git
cd job-forwarder
```

## Step 2: Create a Google Cloud OAuth Client

1. Go to [Google Cloud Console](https://console.cloud.google.com)
2. Create a new project (or use existing) — name it `job-forwarder`
3. Enable APIs:
   - Go to **APIs & Services > Library**
   - Search and enable **Google Sheets API**
   - Search and enable **Google Drive API**
4. Configure OAuth consent screen:
   - Go to **APIs & Services > OAuth consent screen**
   - User type: **External**
   - App name: `Job Forwarder`
   - Add your email as a test user
   - Save
5. Create OAuth client:
   - Go to **APIs & Services > Credentials**
   - Click **Create Credentials > OAuth client ID**
   - Application type: **Desktop app**
   - Name: `job-forwarder-desktop`
   - Click **Create**
   - Click **Download JSON**
   - Save as `setup/credentials.json`

## Step 3: Create the Google Sheet

1. Go to [Google Sheets](https://sheets.google.com) and create a new spreadsheet
2. Name it `Job Forwarder Queue`
3. Copy the Sheet ID from the URL:
   ```
   https://docs.google.com/spreadsheets/d/YOUR_SHEET_ID_HERE/edit
   ```

## Step 4: Configure Environment

Create a `.env` file in the project root:

```bash
cp .env.example .env
```

Edit `.env`:
```
GOOGLE_SHEET_ID=your-sheet-id-here
# Your phone number in international format, used for WhatsApp pairing-code login
WA_PHONE_NUMBER=+15551234567
# Legacy (optional) — only used by the old Selenium fallback; not needed for normal setup
# CHROME_PROFILE_PATH=C:\Users\YourName\projects\job-forwarder\chrome-profile
```

## Step 5: Authenticate with Google (First Time Only)

```bash
cd agent
pip install -r requirements.txt
python -c "from sheets import _get_creds; _get_creds()"
```

This opens your browser for Google login. After authorizing, a `setup/token.json` file is created. Subsequent runs use this token automatically.

## Step 6: Set Up the Sheet

Run the setup script to create Queue and Recipients tabs:

```bash
python -c "
from sheets import _get_creds
from config import GOOGLE_SHEET_ID
import gspread

creds = _get_creds()
client = gspread.authorize(creds)
sheet = client.open_by_key(GOOGLE_SHEET_ID)

# Create Queue tab
ws = sheet.sheet1
ws.update_title('Queue')
ws.update('A1:I1', [['ID', 'Status', 'Subject', 'Body', 'Company', 'Source', 'DateReceived', 'DateSent', 'RetryCount']])

# Create Recipients tab
rs = sheet.add_worksheet(title='Recipients', rows=50, cols=4)
rs.update('A1:D2', [['Name', 'Type', 'Keywords', 'Active'], ['Your WhatsApp Group Name Here', 'group', '', 'TRUE']])

print('Sheet setup complete!')
"
```

## Step 7: Build and Run with Docker

```bash
cd ..   # back to project root
docker compose build
docker compose up -d
```

## Step 8: Link WhatsApp (First Time Only)

The `wa-service` container connects to WhatsApp directly over its protocol — no browser, no QR window. You link your account with a **pairing code** (or an ASCII QR printed to the logs).

Easiest path — run the auth helper, which stops `wa-service`, wipes any old session, restarts, and prints the pairing code:

```bash
# Linux / macOS
./scripts/whatsapp-auth.sh

# Windows (PowerShell)
.\scripts\whatsapp-auth.ps1
```

Or do it manually by reading the logs:

```bash
docker compose logs wa-service
```

Then on your phone:

1. Open WhatsApp > **Settings > Linked Devices > Link a Device**
2. Tap **Link with phone number instead**
3. Enter the pairing code shown in the logs (this requires `WA_PHONE_NUMBER` set in `.env`)

If you prefer scanning, the same logs also print an ASCII QR code you can scan from the **Link a Device** screen. Once linked, the session key is saved to the `wa-service/auth/` volume and reused automatically.

## Step 9: Add Jobs to the Queue

Add rows to the Queue tab in your Google Sheet with Status = `PENDING`:

| Column | Description | Example |
|--------|-------------|---------|
| A: ID | Unique identifier | 20260414_120000_001 |
| B: Status | Must be `PENDING` | PENDING |
| C: Subject | Job title | Senior Data Engineer - Remote |
| D: Body | Full job description | Requirements, responsibilities... |
| E: Company | Company name | Google (via Recruiter) |
| F: Source | Recruiter email | recruiter@example.com |
| G: DateReceived | When received | 2026-04-14 12:00:00 |
| H: DateSent | Leave empty | |
| I: RetryCount | Set to 0 | 0 |

The agent polls every 2 hours and sends all PENDING jobs as one combined message.

## Step 10: Manage Recipients

Edit the **Recipients** tab in your Google Sheet. Columns:

| Column | Description | Example |
|--------|-------------|---------|
| A: Name | Exact WhatsApp group name or contact name | Data Eng Jobs |
| B: Type | `group` or `individual` | group |
| C: Keywords | Optional filter — only matching jobs go here (blank = all) | remote, senior |
| D: Active | `TRUE` to send, `FALSE` to pause | TRUE |

- Add a row to add a recipient; set Active to `FALSE` (or delete the row) to stop sending.
- Changes take effect on the next poll cycle (no restart needed).

> Legacy: a single-column **Groups** tab (just group names) is still read as a fallback if no Recipients tab exists.

## Common Commands

```bash
# View logs
docker compose logs -f

# Stop the agent
docker compose down

# Restart after config changes
docker compose down && docker compose build && docker compose up -d

# Watch the WhatsApp service (pairing codes, link status, send activity)
docker compose logs -f wa-service

# Check that wa-service is up and logged in
docker exec wa-service node -e "require('http').get('http://localhost:3000/health',r=>{let d='';r.on('data',c=>d+=c);r.on('end',()=>console.log(d))})"
# Expect: {"ready":true,"loggedIn":true,...}

# Re-link WhatsApp (wipes session, prints a fresh pairing code)
./scripts/whatsapp-auth.sh        # or .\scripts\whatsapp-auth.ps1 on Windows
```

## Troubleshooting

| Issue | Solution |
|-------|----------|
| `wa-service` not ready / health shows `loggedIn:false` | Re-link with `./scripts/whatsapp-auth.sh` (or `.\scripts\whatsapp-auth.ps1`) |
| No pairing code in logs | Ensure `WA_PHONE_NUMBER=+<countrycode><number>` is set in `.env`, then re-run the auth helper |
| WhatsApp asks to link again | Session expired — run the auth helper to wipe `wa-service/auth/` and re-pair |
| OAuth token expired | Run `python -c "from sheets import _get_creds; _get_creds()"` locally |
| Jobs not sending | Check `docker compose logs -f wa-service` and the health command for errors |
| Recipient not found | Ensure the Name in the Recipients tab matches the WhatsApp group/contact exactly (case-sensitive) |
