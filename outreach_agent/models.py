"""Core data models for the paid video editing outreach pipeline."""

from __future__ import annotations

from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
import hashlib
import re
from typing import Any


def utc_now_iso() -> str:
    """Return an ISO-8601 UTC timestamp string."""
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def normalize_text(value: str) -> str:
    """Normalize text for stable deduplication keys."""
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9@.+/-]+", " ", value.lower())).strip()


@dataclass
class PortfolioProject:
    """One showcase project extracted from the portfolio HTML."""

    index: int
    title: str
    category: str
    tools: str
    desc: str
    role: str
    duration: str
    keywords: tuple[str, ...] = ()


@dataclass
class ApplicantProfile:
    """Applicant identity and portfolio metadata."""

    name: str
    email: str
    portfolio_url: str
    headline: str
    bio: str
    toolkit: str
    capabilities: str
    track: str = "video"
    projects: list[PortfolioProject] = field(default_factory=list)


@dataclass
class Lead:
    """A candidate job, internship, or creator/agency gig."""

    source: str
    title: str
    company_or_creator: str
    url: str
    description: str = ""
    location: str = "Remote / India"
    contact_email: str = ""
    published_at: str = ""
    pay_text: str = ""
    pay_status: str = "NEEDS_PAY_CHECK"  # CONFIRMED_PAID | NEEDS_PAY_CHECK | UNPAID_REJECTED | STALE_REJECTED | SCAM_REJECTED
    pay_reason: str = ""
    role_kind: str = "general"
    matched_project: str = "Talking Head Video Example"
    apply_channel: str = "portal"  # email | portal
    status: str = "new"  # new | drafted | applied | replied | skipped
    email_subject: str = ""
    email_body: str = ""
    linkedin_note: str = ""
    short_pitch: str = ""
    track: str = "video"  # video | tutor
    lead_id: str = ""
    collected_at: str = field(default_factory=utc_now_iso)
    raw_meta: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.lead_id:
            self.lead_id = self.compute_id()
        if not self.apply_channel:
            self.apply_channel = "email" if self.contact_email else "portal"

    def compute_id(self) -> str:
        """Compute a deterministic deduplication key scoped per track."""
        if self.url.strip():
            base = f"{self.track}:url:{self.url.strip().lower().rstrip('/')}"
        elif self.contact_email.strip():
            base = f"{self.track}:email:{self.contact_email.strip().lower()}:{normalize_text(self.title)}"
        else:
            base = f"{self.track}:org:{normalize_text(self.company_or_creator)}:{normalize_text(self.title)}"
        return hashlib.sha256(base.encode("utf-8")).hexdigest()[:16]

    def dedupe_aliases(self) -> list[str]:
        """Return track-scoped secondary keys to prevent duplicate outreach."""
        aliases = [self.lead_id]
        if self.contact_email.strip():
            aliases.append(f"{self.track}:email:{self.contact_email.strip().lower()}")
        org_key = normalize_text(self.company_or_creator)
        title_key = normalize_text(self.title)
        if org_key and title_key:
            aliases.append(f"{self.track}:org_title:{org_key}:{title_key}")
        return aliases

    def to_dict(self) -> dict[str, Any]:
        """Convert to a flat serializable dictionary."""
        return asdict(self)
