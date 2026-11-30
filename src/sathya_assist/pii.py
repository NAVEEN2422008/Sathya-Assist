"""
Shared PII redaction helpers for Sathya Assist.

Email patterns MUST execute before register-number and phone patterns so that
addresses such as '41110045@sathyabama.ac.in' are redacted cleanly as
'[STUDENT_EMAIL_REDACTED]' rather than '[STUDENT_REG_NO_REDACTED]@sathyabama.ac.in'.
"""

import re
from typing import List, Tuple

from src.sathya_assist.config import (
    PII_GENERIC_PERSONAL_EMAIL,
    PII_PHONE_PATTERN,
    PII_REGISTER_NUMBER_PATTERN,
    PII_STUDENT_EMAIL_PATTERN,
)


def redact_pii_with_audit(text: str) -> Tuple[str, List[str]]:
    """Redacts emails, student register numbers, and phone numbers, returning (redacted_text, audit_log)."""
    if not text:
        return text, []

    redactions: List[str] = []

    def mask_email(match: re.Match) -> str:
        email = match.group(0)
        redactions.append(f"Redacted Student Email: {email}")
        return "[STUDENT_EMAIL_REDACTED]"

    # Run email patterns BEFORE register-number and phone patterns
    text = re.sub(PII_STUDENT_EMAIL_PATTERN, mask_email, text)
    text = re.sub(PII_GENERIC_PERSONAL_EMAIL, mask_email, text)

    def mask_reg(match: re.Match) -> str:
        reg = match.group(0)
        redactions.append(f"Redacted Register Number: {reg[:2]}XXXX{reg[-2:]}")
        return "[STUDENT_REG_NO_REDACTED]"

    text = re.sub(PII_REGISTER_NUMBER_PATTERN, mask_reg, text)

    def mask_phone(match: re.Match) -> str:
        phone = match.group(0)
        redactions.append(f"Redacted Phone Number: {phone[:3]}XXXX{phone[-3:]}")
        return "[PHONE_REDACTED]"

    text = re.sub(PII_PHONE_PATTERN, mask_phone, text)

    return text, redactions


def redact_pii(text: str) -> str:
    """Redacts student emails, register numbers, and phone numbers from text."""
    redacted, _ = redact_pii_with_audit(text)
    return redacted
