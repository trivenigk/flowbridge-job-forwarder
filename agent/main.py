"""Job Forwarder Agent — main entry point.

Polls a Google Sheet for PENDING jobs and forwards them to WhatsApp groups.
Runs continuously on a configurable interval using the `schedule` library.
"""

import logging
import signal
import sys
import time

import schedule

from config import CHECK_INTERVAL_SECONDS, LOG_FILE, JOBS_PER_BATCH, BATCH_DELAY_SECONDS
from gmail_ingest import ingest_gmail_jobs
from sheets import get_pending_jobs, mark_sent, mark_failed, get_recipients
from whatsapp import WhatsAppSender, format_message

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s — %(message)s",
    handlers=[
        logging.FileHandler(LOG_FILE, encoding="utf-8"),
        logging.StreamHandler(sys.stdout),
    ],
)
logger = logging.getLogger("job-forwarder")

# ---------------------------------------------------------------------------
# Globals
# ---------------------------------------------------------------------------

sender: WhatsAppSender | None = None
_shutdown = False


def _handle_signal(signum, _frame):
    """Set the shutdown flag on SIGINT / SIGTERM."""
    global _shutdown
    logger.info("Received signal %s — shutting down after current cycle", signum)
    _shutdown = True


# ---------------------------------------------------------------------------
# Core loop
# ---------------------------------------------------------------------------


def process_jobs() -> None:
    """Scan Gmail for new jobs, then send pending jobs to WhatsApp groups."""
    # Step 1: Ingest new job emails from Gmail into the Sheet
    try:
        new_count = ingest_gmail_jobs()
        if new_count:
            logger.info("Ingested %d new job(s) from Gmail", new_count)
    except Exception:
        logger.exception("Gmail ingestion failed — continuing with existing queue")

    # Step 2: Fetch pending jobs from Sheet (retry with backoff)
    jobs = None
    for attempt in range(1, 4):
        try:
            jobs = get_pending_jobs()
            break
        except Exception:
            if attempt < 3:
                wait = attempt * 30
                logger.warning("Sheet fetch failed (attempt %d/3), retrying in %ds...", attempt, wait)
                time.sleep(wait)
            else:
                logger.exception("Failed to fetch jobs from Google Sheet after 3 attempts")
                return

    if not jobs:
        logger.info("No pending jobs — sleeping")
        return

    separator = "\n\n" + "=" * 40 + "\n\n"

    recipients = get_recipients()
    logger.info("Loaded %d recipient(s)", len(recipients))

    # Per-recipient: filter jobs matching their keywords
    job_send_status = {job["row"]: True for job in jobs}  # row -> all_sent

    for recipient in recipients:
        name = recipient["name"]
        rtype = recipient["type"]
        keywords = recipient.get("keywords", [])

        if keywords:
            matching = [
                j for j in jobs
                if any(kw in (j.get("subject", "") + " " + j.get("body", "")).lower()
                       for kw in keywords)
            ]
        else:
            matching = jobs

        if not matching:
            logger.info("Recipient '%s' (%s): no matching jobs (kw=%s)",
                        name, rtype, keywords)
            continue

        batches = [matching[i:i + JOBS_PER_BATCH] for i in range(0, len(matching), JOBS_PER_BATCH)]
        total_batches = len(batches)
        logger.info("Recipient '%s' (%s): %d job(s), %d batch(es), kw=%s",
                    name, rtype, len(matching), total_batches, keywords or "ALL")

        for batch_idx, batch in enumerate(batches, start=1):
            combined = separator.join(format_message(job) for job in batch)
            header = (
                f"*Job Alerts {batch_idx}/{total_batches} "
                f"({len(batch)} job{'s' if len(batch) != 1 else ''}) "
                f"- {time.strftime('%B %d, %Y')}*\n\n"
            )
            full_message = header + combined

            ok = sender.send_to_group(name, full_message)
            time.sleep(3)

            if not ok:
                # Mark all jobs in this batch as failed for this recipient
                for job in batch:
                    job_send_status[job["row"]] = False

            if batch_idx < total_batches:
                logger.info("Batch %d/%d to '%s' done. Waiting %ds...",
                            batch_idx, total_batches, name, BATCH_DELAY_SECONDS)
                time.sleep(BATCH_DELAY_SECONDS)

    # Mark each job — SENT if reached every applicable recipient, else FAILED
    for job in jobs:
        if job_send_status.get(job["row"], False):
            try:
                mark_sent(job["row"])
            except Exception:
                logger.exception("Failed to mark row %d as SENT", job["row"])
        else:
            try:
                mark_failed(job["row"], job["retry_count"])
            except Exception:
                logger.exception("Failed to mark row %d as FAILED", job["row"])


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


def main() -> None:
    global sender

    signal.signal(signal.SIGINT, _handle_signal)
    signal.signal(signal.SIGTERM, _handle_signal)

    logger.info("=== Job Forwarder Agent starting ===")
    logger.info("Check interval: %d seconds", CHECK_INTERVAL_SECONDS)
    logger.info("Groups: loaded dynamically from Sheet")

    # Start the browser once and keep it open
    sender = WhatsAppSender()
    try:
        sender.start()
    except Exception:
        logger.exception("Could not start WhatsApp Web — exiting")
        sys.exit(1)

    # Schedule the job
    schedule.every(CHECK_INTERVAL_SECONDS).seconds.do(process_jobs)

    # Run once immediately on startup
    process_jobs()

    # Poll loop
    try:
        while not _shutdown:
            schedule.run_pending()
            time.sleep(1)
    finally:
        logger.info("Shutting down browser...")
        sender.close()
        logger.info("=== Job Forwarder Agent stopped ===")


if __name__ == "__main__":
    main()
