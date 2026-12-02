"""Delivery adapters. Local/dev uses a logging sender; an SMTP/SES adapter can implement the same protocol."""

import logging
from typing import Protocol

from insurance_shared.logging import mask_email

logger = logging.getLogger(__name__)


class EmailSender(Protocol):
    def send(self, to: str, subject: str, body: str) -> None: ...


class LogEmailSender:
    def send(self, to: str, subject: str, body: str) -> None:
        logger.info("email.sent", extra={"to": mask_email(to), "subject": subject})
