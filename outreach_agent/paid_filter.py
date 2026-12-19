"""Strict paid-only classifier, unpaid/stale filter, and public email extractor."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import re
from typing import Iterable

from .models import Lead

UNPAID_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"(?<!\bnot\s)(?<!\bno\s)(?<!\bnever\s)\bunpaid\b", re.IGNORECASE),
    re.compile(r"\bno\s+stipend\b", re.IGNORECASE),
    re.compile(r"\bwithout\s+(?:any\s+)?(?:pay|stipend|salary|compensation)\b", re.IGNORECASE),
    re.compile(r"\b(?:for|only)\s+(?:exposure|experience|credit|portfolio)\b", re.IGNORECASE),
    re.compile(r"\bvolunteer\b", re.IGNORECASE),
    re.compile(r"\bcertificate\s+only\b", re.IGNORECASE),
    re.compile(r"\bcommission[\s-]+only\b", re.IGNORECASE),
    re.compile(r"\bequity[\s-]+only\b", re.IGNORECASE),
    re.compile(r"\brevenue[\s-]+share[\s-]+only\b", re.IGNORECASE),
    re.compile(r"\bno\s+monetary\s+compensation\b", re.IGNORECASE),
    re.compile(r"\bnon[\s-]?paid\b", re.IGNORECASE),
    re.compile(r"\b0\s*(?:inr|rs|₹|\$|usd)\b", re.IGNORECASE),
)

PAID_PATTERNS: tuple[re.Pattern[str], ...] = (
    # Indian Rupee amounts like ₹2,000 - 10,000, Rs. 5000/month, INR 8k
    re.compile(
        r"(?:₹|\b(?:rs\.?|inr))\s*\d[\d,]*(?:\.\d+)?(?:\s*[kKmM])?(?:\s*[-–to]+\s*(?:₹|\b(?:rs\.?|inr))?\s*\d[\d,]*(?:\.\d+)?(?:\s*[kKmM])?)?(?:\s*(?:/|\s*per\s+)?(?:month|mo|week|wk|video|reel|short|project|hour|hr))?",
        re.IGNORECASE,
    ),
    # Amounts before currency code: 5000 INR, 10k INR/month
    re.compile(
        r"\b\d[\d,]*(?:\.\d+)?(?:\s*[kK])?(?:\s*[-–to]+\s*\d[\d,]*(?:\.\d+)?(?:\s*[kK])?)?\s*(?:inr|rs\.?|rupees)\b(?:\s*(?:/|\s*per\s+)?(?:month|mo|video|reel|project))?",
        re.IGNORECASE,
    ),
    # USD/EUR/GBP amounts like $15/hr, $25-$50 per video, $500/month
    re.compile(
        r"(?:\$|usd\s*|€|£)\s*\d[\d,]*(?:\.\d+)?(?:\s*[kKmM])?(?:\s*[-–to]+\s*(?:\$|usd\s*|€|£)?\s*\d[\d,]*(?:\.\d+)?(?:\s*[kKmM])?)?(?:\s*(?:/|\s*per\s+)?(?:month|mo|week|wk|video|reel|short|minute|min|project|hour|hr))?",
        re.IGNORECASE,
    ),
    # Explicit paid/stipend statements without ambiguity
    re.compile(r"\bpaid\s+(?:internship|intern|role|gig|opportunity|position|trial|test)\b", re.IGNORECASE),
    re.compile(r"\bmonthly\s+stipend\b", re.IGNORECASE),
    re.compile(r"\bstipend\s*[:\-]?\s*(?:yes|available|provided|offered|competitive|negotiable|as per)\b", re.IGNORECASE),
    re.compile(r"\b(?:fixed|monthly)\s+(?:stipend|retainer|salary|pay)\b", re.IGNORECASE),
    re.compile(r"\bpay\s*(?:per\s+(?:video|reel|short|edit|month)|rate|budget)\b", re.IGNORECASE),
)

SCAM_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\b(?:registration|joining|training|enrollment|portal|id|starter\s+kit)\s+fee\b", re.IGNORECASE),
    re.compile(r"\b(?:security|refundable)\s+deposit\b", re.IGNORECASE),
    re.compile(r"\bpay\s+(?:to\s+apply|first|upfront|deposit|before\s+starting)\b", re.IGNORECASE),
    re.compile(r"\bcaptcha\s+(?:typing|entry|solving)\b", re.IGNORECASE),
    re.compile(r"\bform\s+filling\s+(?:job|work)\b", re.IGNORECASE),
    re.compile(r"\bdeposit\s+(?:money|amount|rs\.?|₹|\$)\b", re.IGNORECASE),
)

NEGATED_PAID_PATTERN = re.compile(
    r"\b(?:not|non)\s*-?\s*paid\b|\bno\s+(?:paid|stipend|budget|salary)\b",
    re.IGNORECASE,
)
BENEFIT_PAID_PERKS_PATTERN = re.compile(
    r"\bpaid\s+(?:time\s+off|pto|leave|vacation|holidays?|sick\s+days?|parental\s+leave)\b",
    re.IGNORECASE,
)

ELIGIBLE_LOCATION_TERMS: tuple[str, ...] = (
    "india",
    "worldwide",
    "anywhere",
    "global",
    "apac",
    "asia",
    "remote",
    "delhi",
    "mumbai",
    "bangalore",
    "bengaluru",
    "hyderabad",
    "pune",
    "noida",
    "gurgaon",
    "gurugram",
    "chennai",
    "kolkata",
)
FOREIGN_LOCKED_TERMS: tuple[str, ...] = (
    "united states",
    "usa",
    "u.s.",
    "california",
    "texas",
    "new york",
    "florida",
    "illinois",
    "canada",
    "united kingdom",
    "uk only",
    "europe",
    "emea",
    "latam",
    "americas",
    "argentina",
    "brazil",
    "philippines",
    "australia",
    "cambodia",
    "indonesia",
    "germany",
    "france",
    "spain",
    "uae",
    "singapore",
)

EMAIL_REGEX = re.compile(r"\b[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}\b")
IGNORED_EMAIL_DOMAINS = (
    "example.com",
    "sentry.io",
    "wixpress.com",
    "schema.org",
    "w3.org",
    "noreply@",
)

VIDEO_ROLE_TERMS: tuple[str, ...] = (
    "video editor",
    "video editing",
    "reels editor",
    "reel editor",
    "shorts editor",
    "youtube editor",
    "tiktok editor",
    "ugc video",
    "short-form video",
    "short form video",
    "video producer",
    "post production",
    "post-production",
    "premiere pro",
    "after effects",
    "davinci resolve",
    "final cut",
    "motion graphics",
    "motion designer",
    "film editor",
    "capcut",
)

TUTOR_ACADEMIC_ROLE_TERMS: tuple[str, ...] = (
    "online tutor",
    "home tutor",
    "private tutor",
    "math tutor",
    "mathematics tutor",
    "science tutor",
    "english tutor",
    "hindi tutor",
    "physics tutor",
    "chemistry tutor",
    "coding tutor",
    "k-10",
    "k10",
    "class 10",
    "class 9",
    "class 8",
    "cbse",
    "icse",
    "ncert",
    "foundation teacher",
    "teaching intern",
    "teaching internship",
    "online teaching",
    "tuition",
    "tutoring",
    "doubt solver",
    "doubt solving",
    "homework help",
    "subject matter expert",
    "question paper",
    "question bank",
    "sample paper",
    "test series",
    "test paper",
    "mock test",
    "answer key",
    "solution writer",
    "academic content",
    "academic writer",
    "curriculum developer",
    "textbook solution",
    "stem evaluator",
    "math trainer",
    "stem trainer",
    "edtech",
    "latex",
    "overleaf",
    "tikz",
    "mathtype",
    "equation typing",
    "typesetter",
    "typesetting",
    "premedia",
    "academic formatting",
    "beamer",
)


def extract_public_emails(text: str) -> list[str]:
    """Return deduplicated public contact emails found in job or channel text."""
    found: list[str] = []
    for raw in EMAIL_REGEX.findall(text or ""):
        addr = raw.strip().lower().rstrip(".,;:")
        if any(bad in addr for bad in IGNORED_EMAIL_DOMAINS):
            continue
        if addr.endswith((".png", ".jpg", ".jpeg", ".webp", ".svg", ".gif")):
            continue
        if addr not in found:
            found.append(addr)
    return found


def is_video_editing_relevant(title: str, description: str) -> bool:
    """Return True when the lead appears relevant to video editing or motion design."""
    text = f"{title} {description}".lower()
    return any(term in text for term in VIDEO_ROLE_TERMS)


TUTOR_DISQUALIFY_PATTERN = re.compile(
    r"\b(?:phd|ph\.d\.|postdoc|post-doctoral|doctorate)\b|"
    r"\bfluent\s+in\s+(?:russian|german|spanish|french|japanese|korean|arabic|portuguese|italian|mandarin)\b",
    re.IGNORECASE,
)

NON_HIRING_NOISE_PATTERN = re.compile(
    r"\[for\s+hire\]|\bhow\s+to\s+(?:hire|start|become)\b|\bcosts?\s*(?:&|and)\s*checklist\b|"
    r"\bpricing\s+guide\b|\bsalary\s+guide\b",
    re.IGNORECASE,
)


def is_non_hiring_noise(title: str, url: str = "") -> bool:
    """Return True for blog articles, [For Hire] ads, or rival tutor directories."""
    if NON_HIRING_NOISE_PATTERN.search(title or ""):
        return True
    u = (url or "").lower()
    if "teacheron.com/tutors/" in u:
        return True
    if "accountant" in (title or "").lower() and not any(
        k in (title or "").lower() for k in ("tutor", "teacher", "latex", "subject matter")
    ):
        return True
    return False


def is_tutor_academic_relevant(title: str, description: str) -> bool:
    """Return True when the lead relates to K-10 tutoring, question papers, SME, or LaTeX."""
    text = f"{title} {description}".lower()
    if TUTOR_DISQUALIFY_PATTERN.search(title):
        return False
    return any(term in text for term in TUTOR_ACADEMIC_ROLE_TERMS)


def is_lead_relevant(title: str, description: str, track: str = "video", url: str = "") -> bool:
    """Check role relevance for the selected outreach track and exclude non-hiring noise."""
    if is_non_hiring_noise(title, url):
        return False
    if track == "tutor":
        return is_tutor_academic_relevant(title, description)
    return is_video_editing_relevant(title, description)


def is_location_eligible(location: str) -> bool:
    """Return True when a role appears open to India or Worldwide remote applicants."""
    loc = (location or "").strip().lower()
    if not loc:
        return True
    if any(term in loc for term in ("india", "worldwide", "anywhere", "global", "apac")):
        return True
    if any(term in loc for term in FOREIGN_LOCKED_TERMS):
        return False
    return any(term in loc for term in ELIGIBLE_LOCATION_TERMS) or len(loc) < 40


def parse_iso_datetime(raw: str) -> datetime | None:
    """Parse common ISO / RSS datetime strings into UTC-aware datetime objects."""
    if not raw or not raw.strip():
        return None
    cleaned = raw.strip().replace("Z", "+00:00")
    try:
        dt = datetime.fromisoformat(cleaned)
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        pass

    for fmt in ("%a, %d %b %Y %H:%M:%S %z", "%Y-%m-%d", "%d %b %Y"):
        try:
            dt = datetime.strptime(raw.strip(), fmt)
            return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
        except ValueError:
            continue
    return None


def classify_lead_pay(
    title: str,
    description: str,
    pay_hint: str = "",
    published_at: str = "",
    max_age_days: int = 45,
    now: datetime | None = None,
) -> tuple[str, str, str]:
    """Classify a lead as CONFIRMED_PAID, NEEDS_PAY_CHECK, UNPAID_REJECTED, or STALE_REJECTED.

    Returns (status, extracted_pay_text, reason).
    """
    combined = f"{title}\n{pay_hint}\n{description}".strip()

    # 0. Hard reject fee/deposit/captcha scams common in tutoring and typing postings.
    for pat in SCAM_PATTERNS:
        match = pat.search(combined)
        if match:
            return "SCAM_REJECTED", "", f"Matched fee/scam indicator: '{match.group(0)}'"

    # 1. Hard reject any explicit unpaid / exposure / no-stipend phrasing first.
    for pat in UNPAID_PATTERNS:
        match = pat.search(combined)
        if match:
            return "UNPAID_REJECTED", "", f"Matched unpaid indicator: '{match.group(0)}'"

    if NEGATED_PAID_PATTERN.search(combined):
        return "UNPAID_REJECTED", "", "Matched negated compensation phrasing"

    # 2. Reject stale postings if a reliable date older than max_age_days is present.
    if published_at and max_age_days > 0:
        dt = parse_iso_datetime(published_at)
        ref_now = now or datetime.now(timezone.utc)
        if dt and (ref_now - dt) > timedelta(days=max_age_days):
            age_days = (ref_now - dt).days
            return "STALE_REJECTED", "", f"Posting is {age_days} days old (limit: {max_age_days}d)"

    # 3. Check explicit paid signals (currency amounts, stipend, paid internship, retainer).
    hits: list[str] = []
    for pat in PAID_PATTERNS:
        for m in pat.finditer(combined):
            snippet = re.sub(r"\s+", " ", m.group(0)).strip()
            if snippet and snippet.lower() not in {h.lower() for h in hits}:
                hits.append(snippet)

    if hits:
        # Prefer explicit monetary amounts if present, otherwise first paid signal.
        money_hits = [h for h in hits if re.search(r"[₹$€£]|\binr\b|\brs\b|\busd\b", h, re.IGNORECASE)]
        chosen = money_hits[0] if money_hits else hits[0]
        return "CONFIRMED_PAID", chosen, "Explicit compensation or paid role indicator found"

    # 4. Also allow generic 'stipend' or 'salary' mentions only if not negated or PTO perks.
    cleaned_for_generic = BENEFIT_PAID_PERKS_PATTERN.sub(" ", combined)
    if re.search(r"\bstipend\b|\bsalary\b|\bpaid\b|\bcompensation\b", cleaned_for_generic, re.IGNORECASE):
        return "CONFIRMED_PAID", "Paid / stipend mentioned", "Mentions stipend/salary/paid without unpaid qualifiers"

    return "NEEDS_PAY_CHECK", "", "Compensation not stated; verify paid before applying"


def enrich_lead_classification(lead: Lead, max_age_days: int = 45) -> Lead:
    """Populate contact_email, pay_status, pay_text, and pay_reason on a Lead."""
    if not lead.contact_email:
        emails = extract_public_emails(f"{lead.description}\n{lead.pay_text}")
        if emails:
            lead.contact_email = emails[0]
            lead.apply_channel = "email"

    status, pay_text, reason = classify_lead_pay(
        title=lead.title,
        description=lead.description,
        pay_hint=lead.pay_text,
        published_at=lead.published_at,
        max_age_days=max_age_days,
    )
    lead.pay_status = status
    if pay_text:
        lead.pay_text = pay_text
    lead.pay_reason = reason
    return lead


def filter_leads(
    leads: Iterable[Lead],
    allow_needs_check: bool = False,
    require_video_relevance: bool = True,
    track: str | None = None,
) -> list[Lead]:
    """Keep only paid (and optionally unverified) leads matching the active track."""
    allowed_statuses = {"CONFIRMED_PAID"}
    if allow_needs_check:
        allowed_statuses.add("NEEDS_PAY_CHECK")

    kept: list[Lead] = []
    for lead in leads:
        if lead.pay_status not in allowed_statuses:
            continue
        effective_track = track or lead.track
        if require_video_relevance and not is_lead_relevant(lead.title, lead.description, track=effective_track):
            continue
        kept.append(lead)
    return kept
