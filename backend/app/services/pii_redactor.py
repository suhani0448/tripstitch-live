from dataclasses import dataclass
import re

# 1. Preserve official carrier/hotel support emails needed for recovery drafts
SUPPORT_EMAIL_RE = re.compile(
    r"((?:Airline\s+Support|Front\s+Desk\s+Support|Customer\s+Relations|Support)\s+Email\s*:\s*)"
    r"([A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,})",
    re.IGNORECASE,
)

# 2. Labeled passenger / guest names
NAME_LABEL_RE = re.compile(
    r"((?:Passenger(?:\s+Name)?|Primary\s+Guest|Guest\s+Name|Traveler)\s*:\s*)([^|\r\n]+)",
    re.IGNORECASE,
)

# 3. Booking PNRs, confirmation numbers, transaction IDs, frequent flyer numbers
BOOKING_REF_RE = re.compile(
    r"((?:PNR(?:\s+Number)?|Booking\s+Reference(?:\s*\(PNR\))?|Booking\s+PNR|"
    r"Confirmation\s+Number|Transaction\s+ID|Frequent\s+Flyer)\s*:\s*)"
    r"([A-Z0-9][A-Z0-9-]{4,19})",
    re.IGNORECASE,
)

# 4. Phone numbers (labeled and standalone 10-digit Indian/international mobile formats)
PHONE_LABEL_RE = re.compile(
    r"((?:Contact\s+Mobile|Guest\s+Phone|Mobile|Phone|Contact)\s*:\s*)"
    r"(\+?\d[\d\s().-]{7,18}\d)",
    re.IGNORECASE,
)
MOBILE_STANDALONE_RE = re.compile(r"(?<!\d)(?:\+\d{1,3}[\s-]?)?[6-9]\d{4}[\s-]?\d{5}(?!\d)")

# 5. Personal email addresses (run only after support emails are protected)
GENERIC_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")

# 6. Government IDs (Aadhaar, Passport, PAN) and Payment details (Cards, UPI)
GOV_ID_RE = re.compile(
    r"((?:Government\s+ID|Aadhaar|Passport(?:\s+No\.?)?|PAN)\s*:\s*)([^|\r\n]+)",
    re.IGNORECASE,
)
PAYMENT_RE = re.compile(
    r"((?:Paid\s+By|Payment)\s*:\s*)([^|\r\n]+)",
    re.IGNORECASE,
)
LONG_ACCOUNT_NUM_RE = re.compile(r"(?<!\d)(?:\d[ -]?){12,16}(?!\d)")

# 7. Unnecessary personal metadata (data minimization)
PERSONAL_META_RE = re.compile(
    r"((?:Age/Gender|Seat)\s*:\s*)([^|\r\n]+)",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class RedactionResult:
    sanitized_text: str
    redaction_counts: dict[str, int]
    preserved_support_emails: list[str]


def redact_ticket_pii(raw_text: str) -> RedactionResult:
    """
    Strip passenger names, PNRs, phones, personal emails, government IDs, and
    payment info in memory while preserving carrier schedule data and support emails.
    """
    counts: dict[str, int] = {
        "names": 0,
        "booking_refs": 0,
        "phones": 0,
        "personal_emails": 0,
        "gov_ids": 0,
        "payments": 0,
        "personal_meta": 0,
    }

    # Step A: Temporarily shield official support emails so generic email scrubbing spares them
    protected_slots: dict[str, str] = {}
    preserved_support_emails: list[str] = []

    def _protect_support_email(match: re.Match) -> str:
        token = f"__PROTECTED_SUPPORT_EMAIL_{len(protected_slots)}__"
        label, email = match.group(1), match.group(2)
        protected_slots[token] = f"{label}{email}"
        preserved_support_emails.append(email.lower())
        return token

    text = SUPPORT_EMAIL_RE.sub(_protect_support_email, raw_text)

    # Step B: Redact labeled passenger names and collect them for a second-pass scrub
    detected_names: list[str] = []

    def _scrub_name(match: re.Match) -> str:
        counts["names"] += 1
        raw_name = match.group(2).strip()
        cleaned = re.sub(r"^(?:MR|MRS|MS|DR)\.?\s+", "", raw_name, flags=re.IGNORECASE).strip()
        if len(cleaned) >= 3:
            detected_names.append(cleaned)
        return f"{match.group(1)}[REDACTED_NAME]"

    text = NAME_LABEL_RE.sub(_scrub_name, text)

    # Second pass: scrub any unlabeled repeats of the detected passenger name
    for name in set(detected_names):
        text = re.sub(re.escape(name), "[REDACTED_NAME]", text, flags=re.IGNORECASE)

    # Step C: Redact PNRs, confirmation numbers, transaction IDs, and frequent flyer IDs
    text, n = BOOKING_REF_RE.subn(r"\1[REDACTED_BOOKING_REF]", text)
    counts["booking_refs"] += n

    # Step D: Redact phone numbers
    text, n = PHONE_LABEL_RE.subn(r"\1[REDACTED_PHONE]", text)
    counts["phones"] += n
    text, n = MOBILE_STANDALONE_RE.subn("[REDACTED_PHONE]", text)
    counts["phones"] += n

    # Step E: Redact remaining personal emails
    text, n = GENERIC_EMAIL_RE.subn("[REDACTED_EMAIL]", text)
    counts["personal_emails"] += n

    # Step F: Redact Government IDs, Payment Info, and 12-16 digit card/account numbers
    text, n = GOV_ID_RE.subn(r"\1[REDACTED_ID]", text)
    counts["gov_ids"] += n
    text, n = PAYMENT_RE.subn(r"\1[REDACTED_PAYMENT]", text)
    counts["payments"] += n
    text, n = LONG_ACCOUNT_NUM_RE.subn("[REDACTED_NUMBER]", text)
    counts["payments"] += n

    # Step G: Data minimization for seat / age / gender
    text, n = PERSONAL_META_RE.subn(r"\1[REDACTED_PERSONAL_DETAIL]", text)
    counts["personal_meta"] += n

    # Step H: Restore shielded official support emails
    for token, original in protected_slots.items():
        text = text.replace(token, original)

    return RedactionResult(
        sanitized_text=text,
        redaction_counts=counts,
        preserved_support_emails=preserved_support_emails,
    )
