"""WhatsApp sender — thin HTTP client for the Baileys wa-service.

Replaces the old Selenium/Chrome WhatsApp Web automation (kept in
whatsapp_selenium.py for rollback). No browser, no Xvfb, no VNC.

WhatsAppSender keeps the same interface main.py already uses:
  - start()                 -> wait until the wa-service is logged in/ready
  - send_to_group(name,msg) -> POST /send, returns True/False
  - close()                 -> no-op (no browser to close)
"""

import logging
import time

import requests

from config import MESSAGE_MAX_LENGTH, WA_SERVICE_URL, WA_READY_TIMEOUT

logger = logging.getLogger(__name__)

HEALTH_POLL_SECONDS = 5
SEND_TIMEOUT = 60


class WhatsAppSender:
    """Sends WhatsApp messages by calling the Baileys wa-service over HTTP."""

    def __init__(self):
        self.base_url = WA_SERVICE_URL.rstrip("/")

    def start(self) -> None:
        """Block until wa-service reports it is logged in and ready.

        On first run the service needs a one-time pairing (QR or pairing code,
        shown in the wa-service logs). Raises on timeout so the supervisor
        (restart: unless-stopped) relaunches the agent.
        """
        deadline = time.time() + WA_READY_TIMEOUT
        warned_login = False
        while time.time() < deadline:
            try:
                resp = requests.get(f"{self.base_url}/health", timeout=10)
                data = resp.json()
                if data.get("ready"):
                    logger.info(
                        "wa-service ready (groups cached: %s)", data.get("groups")
                    )
                    return
                if not data.get("loggedIn") and not warned_login:
                    logger.warning(
                        "wa-service not logged in yet — complete pairing "
                        "(check wa-service logs for QR / pairing code)."
                    )
                    warned_login = True
                else:
                    logger.info("Waiting for wa-service to be ready...")
            except requests.RequestException as exc:
                logger.debug("wa-service not reachable yet: %s", exc)
            time.sleep(HEALTH_POLL_SECONDS)

        logger.error("wa-service not ready within %ds — exiting", WA_READY_TIMEOUT)
        raise TimeoutError("wa-service not ready")

    def send_to_group(self, group_name: str, message: str) -> bool:
        """POST a message to a group/contact by name (or phone/JID).

        Returns True on success, False on any failure (caller handles retry).
        """
        try:
            resp = requests.post(
                f"{self.base_url}/send",
                json={"to": group_name, "message": message},
                timeout=SEND_TIMEOUT,
            )
            if resp.status_code == 200 and resp.json().get("ok"):
                logger.info("Message sent to '%s'", group_name)
                return True
            # Non-200 or ok:false — surface the service's error reason
            try:
                reason = resp.json().get("error", resp.text)
            except ValueError:
                reason = resp.text
            logger.error(
                "Failed to send to '%s' (HTTP %d): %s",
                group_name, resp.status_code, reason,
            )
            return False
        except requests.RequestException as exc:
            logger.error("wa-service request failed for '%s': %s", group_name, exc)
            return False

    def close(self) -> None:
        """No browser to close — kept for interface compatibility."""
        return None


def format_message(job: dict) -> str:
    """Format a job dict into a structured WhatsApp message.

    Args:
        job: dict with keys subject, body, company, source, date_received.

    Returns:
        Formatted message string, body truncated to MESSAGE_MAX_LENGTH.
    """
    import re
    body = job.get("body", "").strip()
    # Clean body: collapse multiple blank lines, strip CSS/HTML remnants
    body = re.sub(r'<style[^>]*>.*?</style>', '', body, flags=re.IGNORECASE | re.DOTALL)
    body = re.sub(r'<[^>]+>', '', body)
    body = re.sub(r'@import\s+url\([^)]*\);?', '', body)
    body = re.sub(r'\{[^}]*\}', '', body)  # remove CSS blocks { ... }
    body = re.sub(r'https?://\S+', '', body)  # remove URLs
    body = re.sub(r'&[a-zA-Z]+;', ' ', body)  # remove HTML entities
    body = re.sub(r'-{5,}', '', body)  # remove long dashes
    # Remove personal name references
    body = re.sub(r'\bTriveni\b\s*(Ganta|Gopala Krishna Ganta)?', '', body, flags=re.IGNORECASE)
    body = re.sub(r'(Hi|Hello|Dear|Hey)\s*,?\s*\n?', '', body, count=2)  # strip greetings
    # Collapse whitespace
    lines = [line.strip() for line in body.split('\n')]
    cleaned = []
    blank_count = 0
    for line in lines:
        if not line:
            blank_count += 1
            if blank_count <= 1:
                cleaned.append('')
        else:
            blank_count = 0
            cleaned.append(line)
    body = '\n'.join(cleaned).strip()
    # Extract phone numbers from full body BEFORE truncation
    # Order matters: longer/intl patterns first so US pattern doesn't eat parts of intl
    phone_patterns = [
        r'\+91[\s.-]?\d{5}[\s.-]?\d{5}\b',                             # India: +91 98765 43210
        r'\+\d{1,3}[\s.-]?\d{6,12}\b',                                 # Generic intl
        r'\+?1?[\s.-]?\(?(\d{3})\)?[\s.-]?(\d{3})[\s.-]?(\d{4})\b',  # US: 555-123-4567
    ]
    raw_body = job.get("body", "")
    found_phones = {}  # last-10-digits -> formatted
    spans_used = []
    for pat in phone_patterns:
        for m in re.finditer(pat, raw_body):
            # Skip if overlaps with already-matched span (prevents intl numbers matching as US)
            if any(s <= m.start() < e or s < m.end() <= e for s, e in spans_used):
                continue
            phone = m.group(0).strip()
            digits = re.sub(r'\D', '', phone)
            if not (10 <= len(digits) <= 13):
                continue
            key = digits[-10:]  # canonical: last 10 digits
            if key not in found_phones:
                found_phones[key] = phone
                spans_used.append((m.start(), m.end()))
    phone_str = " | ".join(list(found_phones.values())[:3]) if found_phones else None

    if len(body) > MESSAGE_MAX_LENGTH:
        body = body[:MESSAGE_MAX_LENGTH] + "..."

    company = job.get("company", "N/A")
    subject = job.get("subject", "No Subject")
    source = job.get("source", "N/A")
    date_received = job.get("date_received", "")

    contact_line = f"\U0001f4e7 Source: {source}\n"
    if phone_str:
        contact_line += f"\U0001f4de Phone: {phone_str}\n"

    msg = (
        f"\U0001f4cb *Job Alert*\n"
        f"\U0001f3e2 *Company:* {company}\n"
        f"\U0001f4cc *{subject}*\n"
        f"\n"
        f"{body}\n"
        f"\n"
        f"{contact_line}"
        f"\U0001f4c5 {date_received}\n"
        f"\n"
        f"⚠️ _Disclaimer: If interested, please reach out to the contact provided above. "
        f"Do not contact me regarding this posting._"
    )
    return msg
