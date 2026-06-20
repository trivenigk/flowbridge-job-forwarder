"""Configuration settings for the job-forwarder agent."""

import os
from dotenv import load_dotenv

load_dotenv()

# Google Sheets
GOOGLE_SHEET_ID = os.getenv("GOOGLE_SHEET_ID", "")  # to be filled
GOOGLE_SHEET_NAME = "Queue"

# WhatsApp
WHATSAPP_GROUPS = ["Submissions : DATA ENGINEER", "AAA Job Alerts"]
WHATSAPP_WEB_URL = "https://web.whatsapp.com"  # legacy (Selenium fallback only)
CHROME_PROFILE_PATH = os.getenv("CHROME_PROFILE_PATH", "")  # legacy (Selenium fallback only)

# Baileys wa-service (Node sidecar that talks WhatsApp's protocol, no browser)
WA_SERVICE_URL = os.getenv("WA_SERVICE_URL", "http://wa-service:3000")
WA_READY_TIMEOUT = int(os.getenv("WA_READY_TIMEOUT", "900"))  # wait for login/pairing on start

# Agent
CHECK_INTERVAL_SECONDS = 3600  # check every 1 hour
LOG_FILE = "agent.log"
MAX_RETRIES = 3
MESSAGE_MAX_LENGTH = 2000
JOBS_PER_BATCH = int(os.getenv("JOBS_PER_BATCH", "5"))  # split sends: N jobs per WhatsApp message
BATCH_DELAY_SECONDS = int(os.getenv("BATCH_DELAY_SECONDS", "15"))  # pause between batches

# Gmail ingestion
GMAIL_SEARCH_QUERY = os.getenv(
    "GMAIL_SEARCH_QUERY",
    'newer_than:1d -from:me -category:social '
    # Explicit sender blocks
    '-from:scholastic.com -from:tldrnewsletter.com -from:@message. '
    '-from:aws.amazon.com -from:aws-educate -from:donotreply '
    '-from:no-reply -from:noreply -from:newsletter -from:store@ '
    '-from:marketing@ -from:promo@ -from:deals@ -from:alerts@ '
    '-from:acquire.com -from:grandhomes.com -from:indeed.com '
    '-from:pinkcareers.com -from:beehiiv.com -from:substack.com '
    '('
    # Subject keywords (tech roles only)
    'subject:(engineer OR developer OR analyst OR architect OR consultant '
    'OR python OR azure OR AWS OR GCP OR data OR SQL OR spark '
    'OR fullstack OR backend OR frontend OR devops OR manager OR lead '
    'OR "data engineer" OR "software engineer" OR opening OR hiring OR requirements '
    'OR candidate OR position OR role OR opportunity OR remote OR hybrid OR onsite) '
    # OR known recruiter domain (body is job even if subject vague)
    'OR from:(@empowerprofessionals.com OR @centraprise.com OR @avtechsol.com '
    'OR @clifyx.com OR @smartfolksinc.com OR @accionlabs.com OR @dmsvisions.com '
    'OR @e-solutionsinc.com OR @envisiontechsol.com OR @vdartinc.com '
    'OR @insightglobal.com OR @alku.com OR @metrixit.com OR @mastechdigital.com '
    'OR @compunnel.com OR @covetitinc.com OR @bravotech.com '
    'OR inmail-hit-reply@linkedin.com)'
    ')'
)
GMAIL_MAX_RESULTS = 30

# Credentials (OAuth 2.0 — user login, no service account key needed)
_base = os.path.dirname(os.path.abspath(__file__))
CREDENTIALS_PATH = os.getenv("CREDENTIALS_PATH", os.path.join(_base, "..", "setup", "credentials.json"))
TOKEN_PATH = os.getenv("TOKEN_PATH", os.path.join(_base, "..", "setup", "token.json"))
