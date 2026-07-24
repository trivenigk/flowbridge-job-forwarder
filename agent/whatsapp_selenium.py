"""DEPRECATED — original Selenium/Chrome WhatsApp Web sender (rollback copy).

Kept for rollback only. The active sender is the Baileys HTTP client in
whatsapp.py. Nothing imports this module.

To revert to Selenium you must restore all of the following (they were removed
when the Chrome stack was stripped):
  1. this file's WhatsAppSender into whatsapp.py
  2. `selenium` + `webdriver-manager` in agent/requirements.txt
  3. Chrome + Xvfb/x11vnc/novnc install and the docker-entrypoint.sh ENTRYPOINT
     in the Dockerfile (see git history before the "strip Chrome stack" commit)
  4. chrome-profile volume, VNC ports 5900/6080 and shm_size in
     docker-compose.yml, plus CHROME_PROFILE_PATH in config.py/.env
"""

import glob
import logging
import os
import subprocess
import time

from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import (
    TimeoutException,
    NoSuchElementException,
    WebDriverException,
)
from webdriver_manager.chrome import ChromeDriverManager

from config import WHATSAPP_WEB_URL, CHROME_PROFILE_PATH, MESSAGE_MAX_LENGTH

logger = logging.getLogger(__name__)

PAGE_LOAD_TIMEOUT = 60
ELEMENT_WAIT = 20
SEND_DELAY = 2


class WhatsAppSender:
    """Controls Chrome + WhatsApp Web to send messages to groups."""

    def __init__(self):
        self.driver = None

    @staticmethod
    def _cleanup_profile_locks():
        if not CHROME_PROFILE_PATH:
            return
        for name in ("SingletonLock", "SingletonCookie", "SingletonSocket"):
            path = os.path.join(CHROME_PROFILE_PATH, name)
            try:
                os.remove(path)
            except OSError:
                pass
        try:
            subprocess.run(
                ["taskkill", "/F", "/IM", "chromedriver.exe"],
                capture_output=True, timeout=5,
            )
        except Exception:
            pass

    def start(self) -> None:
        self._cleanup_profile_locks()
        time.sleep(1)

        in_docker = os.environ.get("DISPLAY") == ":99"

        opts = Options()
        if CHROME_PROFILE_PATH:
            opts.add_argument(f"--user-data-dir={CHROME_PROFILE_PATH}")
        opts.add_argument("--no-sandbox")
        opts.add_argument("--disable-dev-shm-usage")
        opts.add_argument("--disable-gpu")
        opts.add_argument("--disable-extensions")
        opts.add_argument("--window-size=1920,1080")

        if in_docker:
            opts.binary_location = "/usr/bin/google-chrome"
            opts.add_argument("--disable-software-rasterizer")
            logger.info("Running in Docker with virtual display")

        service = Service(ChromeDriverManager().install())
        self.driver = webdriver.Chrome(service=service, options=opts)
        self.driver.set_page_load_timeout(PAGE_LOAD_TIMEOUT)

        logger.info("Opening WhatsApp Web...")
        self.driver.get(WHATSAPP_WEB_URL)

        logger.info("Waiting for WhatsApp Web (QR scan via http://localhost:6080/vnc.html if needed)...")
        deadline = time.time() + 600
        while time.time() < deadline:
            try:
                el = self.driver.find_element(By.CSS_SELECTOR, 'div[data-tab="3"]')
                if el.is_displayed():
                    logger.info("WhatsApp Web loaded — session ready")
                    return
            except NoSuchElementException:
                pass
            except WebDriverException as exc:
                logger.debug("Waiting on WhatsApp Web: %s", exc)
            time.sleep(5)

        logger.error("WhatsApp Web login timeout (10 min). Scan QR then restart container.")
        raise TimeoutException("WhatsApp login timeout")

    def _find_search_box(self):
        selectors = [
            (By.CSS_SELECTOR, 'input[data-tab="3"]'),
            (By.CSS_SELECTOR, 'input[aria-label*="Search"]'),
            (By.CSS_SELECTOR, '[data-tab="3"][role="textbox"]'),
        ]
        for by, sel in selectors:
            try:
                el = WebDriverWait(self.driver, 5).until(
                    EC.element_to_be_clickable((by, sel))
                )
                return el
            except (TimeoutException, NoSuchElementException):
                continue
        raise NoSuchElementException("Could not find WhatsApp search box")

    def _find_message_box(self):
        selectors = [
            (By.CSS_SELECTOR, 'div[data-tab="10"] div[contenteditable="true"]'),
            (By.CSS_SELECTOR, 'div[data-tab="10"] p'),
            (By.CSS_SELECTOR, 'div[role="textbox"][data-tab="10"]'),
            (By.CSS_SELECTOR, 'input[data-tab="10"]'),
            (By.CSS_SELECTOR, 'footer div[contenteditable="true"]'),
            (By.CSS_SELECTOR, 'footer input[role="textbox"]'),
        ]
        for by, sel in selectors:
            try:
                el = WebDriverWait(self.driver, 10).until(
                    EC.element_to_be_clickable((by, sel))
                )
                return el
            except (TimeoutException, NoSuchElementException):
                continue
        raise NoSuchElementException("Could not find WhatsApp message box")

    def send_to_group(self, group_name: str, message: str) -> bool:
        import re as _re
        is_phone = bool(_re.match(r'^\+?[\d\s\-\(\)\.]+$', group_name.strip()))

        try:
            if is_phone:
                digits = _re.sub(r'\D', '', group_name)
                self.driver.get(f"https://web.whatsapp.com/send?phone={digits}")
                time.sleep(8)
            else:
                search_box = self._find_search_box()
                search_box.click()
                time.sleep(0.5)
                search_box.clear()
                time.sleep(0.3)
                search_box.send_keys(group_name)
                time.sleep(SEND_DELAY)

                group_el = WebDriverWait(self.driver, ELEMENT_WAIT).until(
                    EC.presence_of_element_located(
                        (By.XPATH, f'//span[@title="{group_name}"]')
                    )
                )
                group_el.click()
                time.sleep(1)

            msg_box = self._find_message_box()
            msg_box.click()
            time.sleep(0.3)

            try:
                connection_ok = self.driver.execute_script(
                    "return !document.body.innerText.match(/Computer not connected|Phone not connected|Connecting|Trying to reach phone/i)"
                )
                if not connection_ok:
                    logger.warning("WhatsApp connection unstable, waiting 15s extra...")
                    time.sleep(15)
            except WebDriverException:
                pass

            escaped = message.replace("\\", "\\\\").replace("`", "\\`").replace("$", "\\$")
            self.driver.execute_script(
                f"""
                const el = arguments[0];
                const dt = new DataTransfer();
                dt.setData('text/plain', `{escaped}`);
                const paste = new ClipboardEvent('paste', {{
                    clipboardData: dt,
                    bubbles: true,
                    cancelable: true,
                }});
                el.dispatchEvent(paste);
                """,
                msg_box,
            )
            time.sleep(1)

            msg_box.send_keys(Keys.ENTER)
            time.sleep(SEND_DELAY + 5)

            try:
                pending = self.driver.execute_script(
                    "return document.querySelectorAll('[data-icon=\"msg-time\"], [data-icon=\"alert-error\"], [aria-label*=\"Pending\"], [aria-label*=\"Retry\"]').length"
                )
                if pending and pending > 0:
                    logger.warning("Message to '%s' may be pending (count=%d) — sleeping 10s for delivery",
                                   group_name, pending)
                    time.sleep(10)
            except WebDriverException:
                pass

            logger.info("Message sent to '%s'", group_name)
            return True

        except (TimeoutException, NoSuchElementException) as exc:
            logger.error("Failed to send to '%s': %s", group_name, exc)
            return False

        except WebDriverException as exc:
            logger.error("Browser error sending to '%s': %s", group_name, exc)
            return False

        finally:
            try:
                body = self.driver.find_element(By.TAG_NAME, "body")
                body.send_keys(Keys.ESCAPE)
                time.sleep(0.5)
            except WebDriverException:
                pass

    def close(self) -> None:
        if self.driver:
            self.driver.quit()
            self.driver = None
            logger.info("Browser closed")
