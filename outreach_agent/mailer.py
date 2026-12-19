"""Safe Gmail Draft creator and rate-limited SMTP batch sender with strict paid-only & dedupe guards."""

from __future__ import annotations

from dataclasses import dataclass
from email.message import EmailMessage
import imaplib
import smtplib
import time

from .models import ApplicantProfile, Lead
from .store import LeadStore


@dataclass
class DispatchResult:
    """Summary of an email draft or send batch."""

    processed: int = 0
    succeeded: int = 0
    skipped_unpaid: int = 0
    skipped_no_email: int = 0
    skipped_duplicate: int = 0
    errors: list[str] = None  # type: ignore[assignment]

    def __post_init__(self) -> None:
        if self.errors is None:
            self.errors = []


def build_email_message(lead: Lead, profile: ApplicantProfile, sender_email: str) -> EmailMessage:
    """Build a standard MIME EmailMessage from a tailored Lead."""
    msg = EmailMessage()
    msg["From"] = f"{profile.name} <{sender_email}>"
    msg["To"] = lead.contact_email
    msg["Reply-To"] = profile.email
    msg["Subject"] = lead.email_subject or f"Video Editor Application — {lead.title}"
    msg.set_content(lead.email_body)
    return msg


def dispatch_email_batch(
    leads: list[Lead],
    store: LeadStore,
    profile: ApplicantProfile,
    sender_email: str,
    app_password: str,
    mode: str = "drafts",  # "dry-run" | "drafts" | "send"
    limit: int = 25,
    delay_seconds: float = 15.0,
) -> DispatchResult:
    """Create Gmail drafts or send approved paid-only email pitches safely.

    Never sends to UNPAID_REJECTED, STALE_REJECTED, or NEEDS_PAY_CHECK leads,
    and never contacts the same recipient email twice.
    """
    result = DispatchResult()
    eligible: list[Lead] = []

    for lead in leads:
        if lead.pay_status != "CONFIRMED_PAID":
            result.skipped_unpaid += 1
            continue
        if not lead.contact_email.strip():
            result.skipped_no_email += 1
            continue
        if store.has_contacted_recipient(lead.contact_email, track=profile.track):
            result.skipped_duplicate += 1
            continue
        if lead.status == "applied":
            result.skipped_duplicate += 1
            continue
        eligible.append(lead)
        if len(eligible) >= limit:
            break

    if not eligible:
        return result

    if mode == "dry-run":
        result.processed = len(eligible)
        result.succeeded = len(eligible)
        return result

    if not sender_email.strip() or not app_password.strip():
        raise ValueError("GMAIL_ADDRESS and GMAIL_APP_PASSWORD must be set for drafts or sending.")

    if mode == "drafts":
        with imaplib.IMAP4_SSL("imap.gmail.com", 993) as imap:
            imap.login(sender_email.strip(), app_password.strip())
            for lead in eligible:
                result.processed += 1
                try:
                    msg = build_email_message(lead, profile, sender_email.strip())
                    imap.append("[Gmail]/Drafts", "\\Draft", imaplib.Time2Internaldate(time.time()), msg.as_bytes())
                    store.record_send(lead.lead_id, lead.contact_email, "email", "draft", track=profile.track)
                    result.succeeded += 1
                except Exception as exc:
                    result.errors.append(f"{lead.contact_email}: {exc}")
        return result

    if mode == "send":
        with smtplib.SMTP_SSL("smtp.gmail.com", 465) as smtp:
            smtp.login(sender_email.strip(), app_password.strip())
            for idx, lead in enumerate(eligible):
                if idx > 0 and delay_seconds > 0:
                    time.sleep(delay_seconds)
                result.processed += 1
                try:
                    msg = build_email_message(lead, profile, sender_email.strip())
                    smtp.send_message(msg)
                    store.record_send(lead.lead_id, lead.contact_email, "email", "sent", track=profile.track)
                    result.succeeded += 1
                except Exception as exc:
                    result.errors.append(f"{lead.contact_email}: {exc}")
        return result

    raise ValueError(f"Unsupported dispatch mode: {mode}")
