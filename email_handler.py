from imap_tools import MailBox, AND
from loguru import logger
import time
from config import IMAP_CONFIG, EMAIL_CHECK
from utils import extract_reset_link

class EmailHandler:
    def __init__(self, email, password):
        self.email = email
        self.password = password
        self.mailbox = None

    def connect(self):
        """Подключение к IMAP серверу"""
        try:
            self.mailbox = MailBox(IMAP_CONFIG['host'])
            self.mailbox.login(self.email, self.password)
            logger.info(f"✅ Connected to IMAP: {self.email}")
            return True
        except Exception as e:
            logger.error(f"❌ IMAP connection failed: {e}")
            return False

    def wait_for_reset_email(self):
        """Ожидание письма для сброса пароля"""
        logger.info(f"⏳ Waiting for password reset email...")

        for attempt in range(EMAIL_CHECK['max_attempts']):
            try:
                messages = self.mailbox.fetch(
                    AND(from_=EMAIL_CHECK['sender'], seen=False),
                    mark_seen=False
                )

                for msg in messages:
                    logger.info(f"📧 New email received: {msg.subject}")

                    body = msg.html or msg.text
                    reset_link = extract_reset_link(body)

                    if reset_link:
                        logger.success(f"🔗 Reset link found: {reset_link[:50]}...")
                        return reset_link

                time.sleep(EMAIL_CHECK['check_interval'])

            except Exception as e:
                logger.warning(f"⚠️ Email check error: {e}")

        logger.error("❌ Reset email not received within timeout")
        return None

    def disconnect(self):
        """Отключение от IMAP"""
        if self.mailbox:
            self.mailbox.logout()
            logger.info("Disconnected from IMAP")