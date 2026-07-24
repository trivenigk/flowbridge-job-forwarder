"""Gmail auto-ingestion for FlowBridge.

Scans Gmail for job-related emails, extracts structured data,
and queues them to the Google Sheet as PENDING rows.
Uses the same OAuth 2.0 credentials as the Sheet module.
"""

import base64
import logging
import re
from datetime import datetime
from email.utils import parsedate_to_datetime

from googleapiclient.discovery import build

from config import GMAIL_SEARCH_QUERY, GMAIL_MAX_RESULTS, MESSAGE_MAX_LENGTH
from sheets import _get_creds, _get_worksheet

logger = logging.getLogger(__name__)


def _get_gmail_service():
    """Build and return a Gmail API service using existing OAuth creds."""
    creds = _get_creds()
    return build("gmail", "v1", credentials=creds)


def _extract_company(from_header: str) -> str:
    """Extract company/sender name from a From header.

    "Acme Jobs <jobs@acme.com>" -> "Acme Jobs"
    "jobs@acme.com"             -> "acme.com"
    """
    match = re.match(r'^(.+?)\s*<.+>$', from_header)
    if match:
        return match.group(1).replace('"', '').strip()
    domain_match = re.search(r'@([\w.-]+)', from_header)
    return domain_match.group(1) if domain_match else from_header


def _strip_html(text: str) -> str:
    """Strip HTML tags, CSS, scripts, and decode entities. Clean for WhatsApp."""
    # Remove entire <head>, <style>, <script> blocks first
    text = re.sub(r'<head[^>]*>.*?</head>', '', text, flags=re.IGNORECASE | re.DOTALL)
    text = re.sub(r'<style[^>]*>.*?</style>', '', text, flags=re.IGNORECASE | re.DOTALL)
    text = re.sub(r'<script[^>]*>.*?</script>', '', text, flags=re.IGNORECASE | re.DOTALL)
    # Remove HTML comments
    text = re.sub(r'<!--.*?-->', '', text, flags=re.DOTALL)
    # Convert structural tags to newlines
    text = re.sub(r'<br\s*/?>', '\n', text, flags=re.IGNORECASE)
    text = re.sub(r'<li[^>]*>', '- ', text, flags=re.IGNORECASE)
    text = re.sub(r'</?(p|div|tr|td|th|h[1-6])[^>]*>', '\n', text, flags=re.IGNORECASE)
    # Remove all remaining HTML tags
    text = re.sub(r'<[^>]+>', '', text)
    # Decode HTML entities
    text = re.sub(r'&nbsp;', ' ', text)
    text = re.sub(r'&bull;', '* ', text)
    text = re.sub(r'&amp;', '&', text)
    text = re.sub(r'&#39;', "'", text)
    text = re.sub(r'&quot;', '"', text)
    text = re.sub(r'&ndash;', '-', text)
    text = re.sub(r'&mdash;', '-', text)
    text = re.sub(r'&rsquo;', "'", text)
    text = re.sub(r'&lsquo;', "'", text)
    text = re.sub(r'&rdquo;', '"', text)
    text = re.sub(r'&ldquo;', '"', text)
    text = re.sub(r'&hellip;', '...', text)
    text = re.sub(r'&[a-zA-Z]+;', '', text)  # catch any remaining entities
    # Remove URLs (tracking links, unsubscribe links, LinkedIn links)
    text = re.sub(r'https?://\S+', '', text)
    # Remove email boilerplate / footers
    text = re.sub(r'(To unsubscribe|If you would like to unsubscribe|click here to unsubscribe|Email opt-out).*', '', text, flags=re.IGNORECASE | re.DOTALL)
    text = re.sub(r'(This email was intended for|You are receiving|LinkedIn and the LinkedIn logo).*', '', text, flags=re.IGNORECASE | re.DOTALL)
    text = re.sub(r'(Confidentiality Notice|The information contained in this|This e-mail and any files).*', '', text, flags=re.IGNORECASE | re.DOTALL)
    text = re.sub(r'(We respect your online privacy|To remove your email address permanently).*', '', text, flags=re.IGNORECASE | re.DOTALL)
    text = re.sub(r'-{5,}', '', text)  # remove long dashes (separators)
    # Collapse whitespace: max 2 consecutive newlines, trim spaces per line
    lines = text.split('\n')
    cleaned = []
    blank_count = 0
    for line in lines:
        line = line.strip()
        if not line:
            blank_count += 1
            if blank_count <= 1:  # allow max 1 blank line
                cleaned.append('')
        else:
            blank_count = 0
            cleaned.append(line)
    text = '\n'.join(cleaned)
    # Remove leading/trailing whitespace
    return text.strip()


def _get_body(payload: dict) -> str:
    """Extract plain text body from Gmail message payload."""
    # Try plain text first
    if payload.get("mimeType") == "text/plain" and payload.get("body", {}).get("data"):
        return base64.urlsafe_b64decode(payload["body"]["data"]).decode("utf-8", errors="replace")

    # Try HTML and strip tags
    if payload.get("mimeType") == "text/html" and payload.get("body", {}).get("data"):
        html = base64.urlsafe_b64decode(payload["body"]["data"]).decode("utf-8", errors="replace")
        return _strip_html(html)

    # Multipart — recurse into parts
    parts = payload.get("parts", [])
    for part in parts:
        mime = part.get("mimeType", "")
        if mime == "text/plain" and part.get("body", {}).get("data"):
            return base64.urlsafe_b64decode(part["body"]["data"]).decode("utf-8", errors="replace")

    # Fallback: try HTML parts
    for part in parts:
        mime = part.get("mimeType", "")
        if mime == "text/html" and part.get("body", {}).get("data"):
            html = base64.urlsafe_b64decode(part["body"]["data"]).decode("utf-8", errors="replace")
            return _strip_html(html)

    # Nested multipart
    for part in parts:
        if part.get("parts"):
            result = _get_body(part)
            if result:
                return result

    return ""


# Minimum chars of NEW (non-quoted) text required for a "Re:" email to count
# as a real posting rather than thread chatter.
RE_MIN_NEW_TEXT = 200


def _strip_quoted_reply(body: str) -> str:
    """Return only the new (non-quoted) text of a reply body.

    Cuts at the first quoted-reply attribution ("On <date> ... wrote:") and
    drops lines beginning with ">", returning the trimmed text above the quote.
    """
    if not body:
        return ""
    m = re.search(r'\bOn .*?wrote:', body, flags=re.DOTALL | re.IGNORECASE)
    head = body[:m.start()] if m else body
    lines = [ln for ln in head.split('\n') if not ln.lstrip().startswith('>')]
    return '\n'.join(lines).strip()


def _new_text_length(body: str) -> int:
    """Length of new (non-quoted) text in a reply body."""
    return len(_strip_quoted_reply(body))


# A domain must have produced this many forwarded jobs before it counts as a
# known recruiter source. The threshold is what makes this safe: leaked promos
# that were SENT once or twice never reach it, while real recruiter domains
# appear 15-80+ times.
TRUSTED_DOMAIN_MIN_SENT = 3

# Explicit "this is a job posting" evidence. Unknown senders must show at least
# one of these; known recruiter domains skip the check.
JOB_SIGNALS = (
    "hiring", "position", "opening", "requirement", "job description",
    "contract", "full time", "fulltime", "full-time", "c2c", "corp to corp",
    "w2", "resume", "consultant", "candidate", "onsite", "hybrid",
    "visa", "h1b", "green card", "usc", "rate", "jd ", "job title",
    "please share", "interested candidates", "immediate joiner",
)


def _sender_domain(from_addr: str) -> str:
    """Extract the lowercase domain from a From header."""
    match = re.search(r'@([\w.-]+)', from_addr or "")
    return match.group(1).lower().strip(".") if match else ""


def build_trusted_domains(rows: list, min_sent: int = TRUSTED_DOMAIN_MIN_SENT) -> set:
    """Derive trusted recruiter domains from the Queue's own history.

    Counts SENT rows per sender domain. The Sheet is its own training signal:
    domains that have repeatedly produced real forwarded jobs are trusted.
    """
    counts = {}
    for row in rows[1:]:  # skip header
        if len(row) > 5 and row[1].strip().upper() == "SENT":
            domain = _sender_domain(row[5])
            if domain:
                counts[domain] = counts.get(domain, 0) + 1
    return {d for d, n in counts.items() if n >= min_sent}


def _is_job_email(
    subject: str,
    from_addr: str,
    body: str = "",
    trusted_domains: set = None,
) -> bool:
    """Filter out non-job emails that slip through the search query.

    Skips: newsletters, SaaS listings, generic career tips, course promotions.
    """
    skip_senders = [
        # Listings/promos
        "acquire.com", "genai.works", "pinkcareers.com", "beehiiv.com",
        "substack.com", "indeed.com", "jobalerts-noreply@linkedin.com",
        # Generic noreply
        "donotreply@", "noreply@", "no-reply@",
        # Corporate careers (not recruiter)
        "talent@ibm.com", "careers@talentintelligence",
        # Newsletters
        "newsletter@", "tldrnewsletter.com", "@tldr.", "dan@tldr",
        "news@", "digest@", "updates@", "hello@",
        "deeplearning.ai", "thebatch@", "@thebatch.",
        "@newsletter.", "@news.", "@mailer.", "@sendgrid.", "@substack.",
        # Partners/vendors
        "databricks.com", "snowflake.com", "atlan.com",
        # Real estate
        "grandhomes.com", "info@grandhomes", "realestate",
        # Recruiter platforms (aggregators, not direct)
        "bullhornstaffing.com",
        # AWS ed/marketing
        "aws.amazon.com", "aws-educate", "amazonses.com", "@aws.",
        # Generic careers/alerts
        "careers@", "alerts@", "notifications@",
        # Commerce / retail
        "scholastic.com", "@message.", "@email.", "@mail.",
        "store@", "shop@", "marketing@", "promo@", "deals@",
        # Social/SaaS app notifications
        "slack.com", "notion.so", "atlassian.com",
        # Training/coaching/community sites
        "freedomwithai.com", "@coach.", "@training.", "@academy.",
        "@learn.", "@courses.", "@school.",
        # Law-of-attraction / manifestation / life-coaching promos
        "miteshkhatri.com", "@miteshkhatri.",
        # Online course platforms (MOOC marketing)
        "mitx", "@mit.edu", "@edx.org", "coursera.org", "udemy.com",
        "@mitxonline",
        # ATS / Workday / corporate confirmations
        "myworkday.com", "@workday", "greenhouse.io", "lever.co",
        "smartrecruiters.com", "@taleo.", "@icims.", "@jobvite.",
        "@brassring.", "@successfactors.", "@bamboohr.",
        # Recruiter bots / auto-screening platforms
        "recruitbots.ai", "@bot.", "noreply-recruiter@", "auto-recruiter@",
        "@phenom.com", "@sense.com", "@paradox.ai", "@mya.com",
    ]
    from_lower = from_addr.lower()
    for skip in skip_senders:
        if skip in from_lower:
            return False

    # Skip reply threads (Re:) UNLESS subject contains strong job keywords
    # (recruiters often blast new postings on existing threads)
    if subject.lower().startswith("re:"):
        job_keywords = ("position", "hiring", "opportunity", "urgent", "requirement",
                        "opening", "role", "consultant", "engineer", "developer",
                        "architect", "analyst")
        if not any(kw in subject.lower() for kw in job_keywords):
            return False
        # Even with a job keyword, require substantial NEW text — a reply that
        # is mostly a quoted thread ("Thanks, left VM") is chatter, not a posting.
        if _new_text_length(body) < RE_MIN_NEW_TEXT:
            return False

    # Skip webinars, events, newsletters, courses
    skip_subjects = [
        # Events
        "webinar", "virtual event", "reminder:", "register now",
        "masterclass", "workshop:", "sign up for", "course:",
        "you're invited", "grand opening", "open house",
        # Live sessions / training
        "we're live", "we are live", "join session", "session 1", "session 2",
        "session 3", "live now", "live!", "join us", "training session",
        "bootcamp", "cohort", "free workshop", "free training",
        "join python", "join java", "join data", "host:",
        # Newsletters / digests
        "newsletter", "weekly digest", "daily digest", "weekly roundup",
        # Promos / sales
        "free ai course", "recession proof",
        # Law-of-attraction / manifestation / coaching promos
        "manifested", "manifestation", "manifesting", "law of attraction",
        # Online course / certificate marketing
        "micromasters", "mitx", "mit learn", "professional certificate",
        "enroll now", "enroll today", "enrollment open", "now exclusively on",
        "% off", "save 25", "save 50", "limited time", "sale ends",
        "last chance", "deal of the day", "summer sale",
        "let their interests", "interests lead",  # scholastic-style promos
        # Account / auth
        "action required", "verify your", "update your",
        "aws builder id", "aws educate", "password reset",
        # Job match spam
        "this role looks like a match", "jobs for you",
        "this job is a match",
        # Application confirmations / ATS receipts
        "application has been received", "thanks for applying",
        "thank you for applying", "we received your application",
        "application received", "application status", "application update",
        "your application", "candidate home", "interview invitation",
        "assessment invitation", "next steps in your", "background check",
        "offer letter", "rejection", "unfortunately",
        # Auto-screening bot reminders
        "[urgent reminder]", "urgent reminder]", "pre-screening",
        "prescreening", "initial screening", "we noticed you haven't",
        "complete your pre-screening", "pre-screening round",
        # News aggregators
        "tldr", "today in ai", "top stories",
    ]
    subj_lower = subject.lower()
    for skip in skip_subjects:
        if skip in subj_lower:
            return False

    # Body-level promo/webinar filter — catches marketing where the SUBJECT looks
    # job-ish ("...opportunity at Apple...") but the BODY is a webinar/course promo.
    body_lower = body.lower()
    skip_body = [
        # Law-of-attraction / manifestation / coaching promos
        "law of attraction", "manifested", "manifestation", "manifesting",
        "advance loa", "advanced loa", " aloa", "your inner state",
        # Webinar / course marketing
        "free webinar", "join our free", "webinar with", "register for the webinar",
        # Newsletter / bulk-mailer chrome. A recruiter writing about a role does
        # not put "view in browser" or a preferences link in the message.
        "view in browser", "view this email in your browser",
        "view online", "submit a tip", "manage your preferences",
        "manage preferences", "manage your subscription",
        "you are receiving this email because", "you're receiving this email because",
        "update your profile", "was sent to you by", "email preferences",
    ]
    for skip in skip_body:
        if skip in body_lower:
            return False

    # Zoom/Meet invite pattern — webinar or interview invites are not job postings
    if "meeting id" in body_lower and (
        "zoom" in body_lower or "webinar" in body_lower or "password:" in body_lower
    ):
        return False

    # Sender reputation. Runs LAST so the blocklists above always win — a domain
    # can never "earn" its way past an explicit block.
    if trusted_domains is not None:
        domain = _sender_domain(from_addr)
        if domain in trusted_domains:
            return True
        # Unknown sender: require explicit job evidence rather than trusting the
        # broad Gmail search query (which matches on single words like "spark").
        if not any(sig in subj_lower or sig in body_lower for sig in JOB_SIGNALS):
            logger.info(
                "Skipped unknown sender '%s' (no job signal): %s",
                domain, subject[:60],
            )
            return False

    return True


def ingest_gmail_jobs() -> int:
    """Scan Gmail for new job emails and queue them to the Google Sheet.

    Returns the number of new jobs queued.
    """
    logger.info("Scanning Gmail for job emails...")

    try:
        service = _get_gmail_service()
    except Exception:
        logger.exception("Failed to build Gmail service")
        return 0

    # Search for matching emails
    try:
        result = service.users().messages().list(
            userId="me",
            q=GMAIL_SEARCH_QUERY,
            maxResults=GMAIL_MAX_RESULTS,
        ).execute()
    except Exception:
        logger.exception("Gmail search failed")
        return 0

    messages = result.get("messages", [])
    if not messages:
        logger.info("No new job emails found in Gmail")
        return 0

    logger.info("Found %d potential job email(s) in Gmail", len(messages))

    # Get existing IDs from the Sheet to avoid re-ingesting
    ws = _get_worksheet()
    existing_rows = ws.get_all_values()
    existing_ids = set()
    existing_subjects = set()
    for row in existing_rows[1:]:  # skip header
        if len(row) > 0 and row[0]:
            existing_ids.add(row[0])
        if len(row) > 2 and row[2]:
            existing_subjects.add(row[2].lower().strip())

    # Derive trusted recruiter domains from the same rows (no extra API call)
    trusted_domains = build_trusted_domains(existing_rows)
    logger.info(
        "Trusted recruiter domains: %d (>=%d forwarded jobs each)",
        len(trusted_domains), TRUSTED_DOMAIN_MIN_SENT,
    )

    queued = 0
    for msg_ref in messages:
        try:
            msg = service.users().messages().get(
                userId="me", id=msg_ref["id"], format="full"
            ).execute()

            # Extract headers
            headers = {h["name"]: h["value"] for h in msg["payload"].get("headers", [])}
            subject = headers.get("Subject", "(No Subject)")
            from_addr = headers.get("From", "")
            date_str = headers.get("Date", "")

            # Extract body (needed by the Re: chatter filter below)
            body = _get_body(msg["payload"])
            if len(body) > MESSAGE_MAX_LENGTH * 2:
                body = body[:MESSAGE_MAX_LENGTH * 2]

            # Filter non-job emails
            if not _is_job_email(subject, from_addr, body, trusted_domains):
                continue

            # For replies, strip the quoted thread so only the new posting
            # text reaches WhatsApp.
            if subject.lower().startswith("re:"):
                body = _strip_quoted_reply(body)

            # Skip if subject already exists in Sheet (quick dedup)
            if subject.lower().strip() in existing_subjects:
                continue

            # Parse date
            try:
                dt = parsedate_to_datetime(date_str)
                date_received = dt.strftime("%Y-%m-%d %H:%M:%S")
            except Exception:
                date_received = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

            # Generate ID from message timestamp
            timestamp = int(msg.get("internalDate", "0")) // 1000
            dt_id = datetime.fromtimestamp(timestamp)
            job_id = dt_id.strftime("%Y%m%d_%H%M%S") + f"_{queued:03d}"

            # Skip if ID already exists
            if job_id in existing_ids:
                continue

            # Extract company
            company = _extract_company(from_addr)

            # Append to Sheet
            row = [
                job_id,
                "PENDING",
                subject,
                body,
                company,
                from_addr,
                date_received,
                "",  # DateSent
                "0",  # RetryCount
            ]
            ws.append_row(row)
            existing_subjects.add(subject.lower().strip())
            queued += 1

            # Mark email as read in Gmail
            try:
                service.users().messages().modify(
                    userId="me",
                    id=msg_ref["id"],
                    body={"removeLabelIds": ["UNREAD"]},
                ).execute()
            except Exception:
                pass  # non-critical

        except Exception:
            logger.exception("Failed to process email %s", msg_ref.get("id", "?"))
            continue

    logger.info("Queued %d new job(s) from Gmail", queued)
    return queued
