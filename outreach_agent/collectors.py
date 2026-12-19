"""Sanctioned public-API, RSS, search-API, YouTube-API, and CSV lead collectors.

Strictly avoids scraping behind login walls, bypassing CAPTCHAs, or automating
LinkedIn/job-board form submissions.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass, field
import html
from pathlib import Path
import re
import time
from typing import Any
from urllib.parse import quote_plus
import xml.etree.ElementTree as ET

from bs4 import BeautifulSoup
import requests

from .models import Lead
from .paid_filter import enrich_lead_classification, extract_public_emails

DEFAULT_TIMEOUT = 15
DEFAULT_HEADERS = {
    "User-Agent": "tanishq-paid-editor-scout/1.0 (+local-job-aggregator)",
    "Accept": "application/json, application/xml, text/xml;q=0.9, */*;q=0.8",
}

XRAY_TEMPLATES: list[dict[str, str]] = [
    {
        "name": "LinkedIn Posts — Paid Video Editor Intern (Email/DM)",
        "query": 'site:linkedin.com/posts "hiring" ("video editor" OR "video editing") intern (paid OR stipend) ("@" OR "gmail" OR "apply")',
        "freshness": "qdr:w",
    },
    {
        "name": "LinkedIn Posts — Reels / Shorts / YouTube Editor Paid",
        "query": 'site:linkedin.com/posts ("looking for" OR "hiring") ("video editor" OR "reels editor" OR "youtube editor") (paid OR stipend OR retainer OR "per video")',
        "freshness": "qdr:w",
    },
    {
        "name": "LinkedIn Posts — Creative & UGC Agencies Hiring Editors",
        "query": 'site:linkedin.com/posts ("video editor intern" OR "junior video editor") (agency OR D2C OR startup) (stipend OR paid) India',
        "freshness": "qdr:m",
    },
    {
        "name": "LinkedIn Jobs — Video Editing Intern (Paid / Stipend India)",
        "query": 'site:linkedin.com/jobs ("video editing" OR "video editor") intern (stipend OR paid) India',
        "freshness": "qdr:w",
    },
    {
        "name": "Internshala — Paid Video Editing Internships",
        "query": 'site:internshala.com/internship/detail "video editing" stipend',
        "freshness": "qdr:w",
    },
    {
        "name": "Unstop — Paid Video Editing Internships",
        "query": 'site:unstop.com/internships ("video editing" OR "video editor") (stipend OR "₹")',
        "freshness": "qdr:m",
    },
    {
        "name": "Wellfound — Startup Video Editor Intern / Junior (Remote)",
        "query": 'site:wellfound.com/jobs ("video editor" OR "video editing") (intern OR junior) remote',
        "freshness": "qdr:m",
    },
    {
        "name": "YTJobs — Paid Junior / Assistant YouTube Editors",
        "query": 'site:ytjobs.co ("video editor" OR "assistant editor" OR "junior")',
        "freshness": "qdr:w",
    },
    {
        "name": "X / Twitter — Founders Hiring Paid Video Editors",
        "query": '(site:x.com OR site:twitter.com) "looking for" "video editor" (paid OR stipend OR "per video" OR monthly) (DM OR email)',
        "freshness": "qdr:w",
    },
    {
        "name": "Indeed India — Video Editor Intern / Junior Paid",
        "query": 'site:in.indeed.com ("video editor" OR "video editing") (intern OR junior OR reels) (stipend OR "₹" OR remote)',
        "freshness": "qdr:w",
    },
    {
        "name": "LinkedIn Posts — Email Direct Video Editor Hiring",
        "query": 'site:linkedin.com/posts ("video editor" OR "reels editor") ("gmail.com" OR "send your portfolio" OR "send reel") (paid OR stipend OR freelance)',
        "freshness": "qdr:m",
    },
]

DIRECT_PORTAL_LINKS: list[dict[str, str]] = [
    {
        "platform": "Internshala (Paid Filter)",
        "url": "https://internshala.com/internships/video-editing-internship/",
        "tip": "Enable the 'Paid' filter + 'Work from home' or your city; sort by Newest.",
    },
    {
        "platform": "Unstop Internships",
        "url": "https://unstop.com/internships",
        "tip": "Search 'Video Editing' and filter by Paid / Remote.",
    },
    {
        "platform": "Wellfound (AngelList)",
        "url": "https://wellfound.com/jobs",
        "tip": "Filter Role: Video Editor / Content, Job type: Internship/Contract, Remote.",
    },
    {
        "platform": "Indeed India",
        "url": "https://in.indeed.com/jobs?q=video+editor+intern+stipend&l=India",
        "tip": "Filter Date Posted -> Last 7 days and Remote / Internship.",
    },
    {
        "platform": "LinkedIn Jobs (Paid/Stipend India)",
        "url": "https://www.linkedin.com/jobs/search/?keywords=%22video%20editor%22%20intern%20(stipend%20OR%20paid)&location=India&f_TPR=r604800",
        "tip": "Logged-in search sorted for Past Week; verify pay before applying.",
    },
    {
        "platform": "YT Jobs",
        "url": "https://ytjobs.co/",
        "tip": "Filter for Junior / Assistant Video Editor roles (creator-paid retainers).",
    },
]

TUTOR_XRAY_TEMPLATES: list[dict[str, str]] = [
    {
        "name": "LinkedIn Posts — Online Tutor Class 1-10 (Paid / Remote)",
        "query": 'site:linkedin.com/posts ("hiring" OR "looking for") ("online tutor" OR "math tutor" OR "science tutor" OR "teaching intern") ("class 10" OR "class 9" OR "CBSE" OR "ICSE" OR "K-10") (paid OR stipend OR hourly OR "@")',
        "freshness": "qdr:w",
    },
    {
        "name": "LinkedIn Posts — Question Paper & Subject Matter Expert (SME)",
        "query": 'site:linkedin.com/posts ("hiring" OR "looking for") ("subject matter expert" OR "question paper" OR "academic content" OR "doubt solver") (CBSE OR ICSE OR math OR science OR K-10) (paid OR freelance OR remote)',
        "freshness": "qdr:m",
    },
    {
        "name": "LinkedIn Posts — LaTeX Typesetter & Math Typing (Remote)",
        "query": 'site:linkedin.com/posts ("hiring" OR "looking for" OR "freelance") ("LaTeX" OR "Overleaf" OR "MathType" OR "equation typing" OR "typesetter") (remote OR paid OR freelance)',
        "freshness": "qdr:m",
    },
    {
        "name": "LinkedIn Jobs — Online Tutor & Academic SME (India Remote)",
        "query": 'site:linkedin.com/jobs ("online tutor" OR "subject matter expert" OR "LaTeX" OR "question paper") (remote OR "work from home") India',
        "freshness": "qdr:w",
    },
    {
        "name": "Internshala — Paid Subject Matter Expert & Teaching Internships",
        "query": 'site:internshala.com/internship/detail ("subject matter expert" OR "teaching" OR "online tutor" OR "LaTeX" OR "question") stipend',
        "freshness": "qdr:w",
    },
    {
        "name": "Unstop — EdTech, Academic Content & Teaching Internships",
        "query": 'site:unstop.com/internships ("tutor" OR "subject matter expert" OR "academic" OR "teaching") (stipend OR "₹")',
        "freshness": "qdr:m",
    },
    {
        "name": "Indeed / Publishers — LaTeX Typesetting & Question Paper Typing",
        "query": '(site:in.indeed.com OR site:naukri.com) ("LaTeX" OR "question paper" OR "subject matter expert" OR "online tutor") ("work from home" OR remote)',
        "freshness": "qdr:w",
    },
    {
        "name": "AI STEM Evaluation — Math / Science / Academic Trainers",
        "query": '(site:linkedin.com/jobs OR site:wellfound.com OR site:outlier.ai OR site:alignerr.com) ("math" OR "science" OR "STEM" OR "LaTeX") ("AI trainer" OR "evaluator" OR "annotation") remote',
        "freshness": "qdr:m",
    },
    {
        "name": "X / Twitter — Hiring Tutors, Question Paper & LaTeX Freelancers",
        "query": '(site:x.com OR site:twitter.com) ("looking for" OR "hiring") ("online tutor" OR "LaTeX" OR "question paper" OR "math tutor") (paid OR DM OR email)',
        "freshness": "qdr:w",
    },
    {
        "name": "LinkedIn Posts — Direct Email Tutor / SME / LaTeX Hiring",
        "query": 'site:linkedin.com/posts ("online tutor" OR "subject matter expert" OR "LaTeX" OR "question paper") ("gmail.com" OR "email" OR "apply") (paid OR stipend OR freelance)',
        "freshness": "qdr:m",
    },
    {
        "name": "EdTech & Coaching SME / Question Bank Freelance India",
        "query": '("PhysicsWallah" OR "Vedantu" OR "Chegg" OR "Oswaal" OR "Educart" OR "Testbook" OR "Codingal") ("subject matter expert" OR "online tutor" OR "question paper" OR "doubt solver") (freelance OR remote OR part time) India',
        "freshness": "qdr:m",
    },
    {
        "name": "TeacherOn — Paid Online Class 1-10 & LaTeX Leads",
        "query": 'site:teacheron.com ("class 10" OR "class 9" OR "math" OR "science" OR "LaTeX") ("online" OR "remote")',
        "freshness": "qdr:w",
    },
    {
        "name": "Remote LaTeX / Equation Typing / Premedia Freelance",
        "query": '("LaTeX typesetter" OR "LaTeX freelancer" OR "MathType" OR "question paper typing") (remote OR freelance OR "work from home") (India OR worldwide) ("₹" OR "$" OR paid)',
        "freshness": "qdr:m",
    },
]

TUTOR_PORTAL_LINKS: list[dict[str, str]] = [
    {
        "platform": "Superprof India (Set Your Rate)",
        "url": "https://www.superprof.co.in/become-a-teacher.html",
        "tip": "List Class 1-10 Math, Science, English, SST & LaTeX coaching; set ₹300-₹800+/hr.",
    },
    {
        "platform": "TeacherOn (Paid Online Tutor Leads)",
        "url": "https://www.teacheron.com/online-tutor-jobs",
        "tip": "Filter by Class 1-10, CBSE/ICSE, Online, and LaTeX / Assignment Help requests.",
    },
    {
        "platform": "Internshala SME & Teaching (Paid)",
        "url": "https://internshala.com/internships/subject-matter-expert-sme-internship/",
        "tip": "Enable Paid + Work From Home; apply to Teaching, Question Bank & Academic SME roles.",
    },
    {
        "platform": "Chegg / Kunduz (Doubt Solving & SME)",
        "url": "https://www.cheggindia.com/qa-experts/",
        "tip": "Apply as a Subject Matter Expert for paid per-question academic solutions.",
    },
    {
        "platform": "Vedantu (Online Teacher / Doubt Expert)",
        "url": "https://www.vedantu.com/become-a-teacher",
        "tip": "Apply for K-10 live classes or part-time doubt-solving roles.",
    },
    {
        "platform": "Indeed India (Tutor, SME & LaTeX Remote)",
        "url": "https://in.indeed.com/jobs?q=online+tutor+OR+LaTeX+OR+%22subject+matter+expert%22&l=Remote",
        "tip": "Watch for registration-fee scams — never pay to apply.",
    },
    {
        "platform": "LinkedIn Jobs (Tutor / SME / LaTeX India)",
        "url": "https://www.linkedin.com/jobs/search/?keywords=(%22online%20tutor%22%20OR%20%22subject%20matter%20expert%22%20OR%20%22LaTeX%22%20OR%20%22question%20paper%22)&location=India&f_WT=2&f_TPR=r604800",
        "tip": "Remote filter + Past Week; target EdTech startups, coaching institutes & publishers.",
    },
    {
        "platform": "Outlier / Alignerr (Remote STEM & LaTeX AI Eval)",
        "url": "https://outlier.ai/",
        "tip": "Paid hourly remote STEM/Math reasoning & formatting evaluation tasks.",
    },
]

VIDEO_SERPER_QUERIES: list[dict[str, str]] = [
    {"name": "LinkedIn Jobs — Video Editor Intern India", "query": "site:linkedin.com inurl:jobs video editor intern stipend India", "freshness": "qdr:m"},
    {"name": "LinkedIn Jobs — Reels & YouTube Editor India", "query": "site:linkedin.com inurl:jobs reels OR youtube video editor remote India", "freshness": "qdr:m"},
    {"name": "LinkedIn Posts — Hiring Video Editor Intern Paid", "query": "site:linkedin.com inurl:posts hiring video editor intern paid India", "freshness": "qdr:m"},
    {"name": "LinkedIn Posts — Looking For Reels Editor Paid", "query": "site:linkedin.com inurl:posts looking for video editor reels paid", "freshness": "qdr:m"},
    {"name": "Internshala — Video Editing Stipend", "query": "site:internshala.com video editing internship stipend", "freshness": "qdr:m"},
    {"name": "Internshala — Motion Graphics & AE Stipend", "query": "site:internshala.com motion graphics after effects internship stipend", "freshness": "qdr:m"},
    {"name": "Unstop — Video Editing Stipend", "query": "site:unstop.com video editing internship stipend", "freshness": "qdr:m"},
    {"name": "Wellfound — Video Editor Remote", "query": "site:wellfound.com video editor intern OR junior remote", "freshness": "qdr:m"},
    {"name": "YTJobs — Video & Assistant Editors", "query": "site:ytjobs.co video editor OR assistant editor", "freshness": "qdr:m"},
    {"name": "Indeed India — Video Editor Intern Stipend", "query": "site:in.indeed.com video editor intern stipend remote", "freshness": "qdr:m"},
    {"name": "Freelance Video Editor Paid Monthly India", "query": "hiring freelance video editor reels shorts paid monthly India", "freshness": "qdr:m"},
    {"name": "YouTube Video Editor Paid Per Video", "query": "hiring youtube video editor paid per video remote", "freshness": "qdr:m"},
]

TUTOR_SERPER_QUERIES: list[dict[str, str]] = [
    {"name": "LinkedIn Jobs — Online Tutor Remote India", "query": "site:linkedin.com inurl:jobs online tutor remote India", "freshness": "qdr:m"},
    {"name": "LinkedIn Jobs — Subject Matter Expert India", "query": "site:linkedin.com inurl:jobs subject matter expert remote India", "freshness": "qdr:m"},
    {"name": "LinkedIn Jobs — LaTeX & Question Paper India", "query": "site:linkedin.com inurl:jobs LaTeX OR question paper India", "freshness": "qdr:m"},
    {"name": "LinkedIn Posts — Hiring Online Tutor Paid", "query": "site:linkedin.com inurl:posts hiring online tutor paid India", "freshness": "qdr:m"},
    {"name": "LinkedIn Posts — Hiring SME Question Paper", "query": "site:linkedin.com inurl:posts hiring subject matter expert India", "freshness": "qdr:m"},
    {"name": "LinkedIn Posts — LaTeX Typesetter Freelance", "query": "site:linkedin.com inurl:posts LaTeX typesetter OR math typing freelance", "freshness": "qdr:m"},
    {"name": "Internshala — SME Internship Stipend", "query": "site:internshala.com subject matter expert internship stipend", "freshness": "qdr:m"},
    {"name": "Internshala — Online Teaching Stipend", "query": "site:internshala.com online teaching internship stipend", "freshness": "qdr:m"},
    {"name": "Internshala — Math & Science Tutor Stipend", "query": "site:internshala.com math OR science tutor internship stipend", "freshness": "qdr:m"},
    {"name": "Unstop — Teaching & SME Stipend", "query": "site:unstop.com subject matter expert OR teaching internship stipend", "freshness": "qdr:m"},
    {"name": "Indeed India — Online Tutor WFH Stipend", "query": "site:in.indeed.com online tutor work from home stipend", "freshness": "qdr:m"},
    {"name": "Indeed India — SME & Question Paper Remote", "query": "site:in.indeed.com subject matter expert OR question paper remote", "freshness": "qdr:m"},
    {"name": "Indeed India — LaTeX Typesetting Remote", "query": "site:in.indeed.com LaTeX typesetting remote India", "freshness": "qdr:m"},
    {"name": "TeacherOn — Online Class 1-10 Math Science", "query": "site:teacheron.com online tutor math science class 10", "freshness": "qdr:m"},
    {"name": "TeacherOn — LaTeX Assignment Online", "query": "site:teacheron.com LaTeX assignment help online", "freshness": "qdr:m"},
    {"name": "AI STEM Math Science Trainers India", "query": "outlier alignerr math science STEM AI trainer remote India", "freshness": "qdr:m"},
    {"name": "EdTech SME Freelance (PW/Vedantu/Chegg)", "query": "PhysicsWallah OR Vedantu OR Chegg OR Kunduz subject matter expert freelance remote", "freshness": "qdr:m"},
    {"name": "Freelance Question Paper & LaTeX Remote", "query": "freelance question paper setter OR LaTeX typesetter paid remote India", "freshness": "qdr:m"},
]

TRACK_QUERIES: dict[str, dict[str, tuple[str, ...]]] = {
    "video": {
        "remotive": ("video editor", "video editing", "motion"),
        "jobicy": ("video", "editor", "motion"),
        "himalayas": ("video editor", "video editing", "reels", "motion designer"),
        "reddit": ("forhire", "VideoEditing", "CreatorServices"),
    },
    "tutor": {
        "remotive": ("tutor", "teacher", "latex", "math", "academic"),
        "jobicy": ("tutor", "teacher", "education", "math", "academic"),
        "himalayas": ("online tutor", "subject matter expert", "latex", "curriculum", "math tutor"),
        "reddit": ("forhire", "slavelabour", "Tutor"),
    },
}


@dataclass
class CollectorReport:
    """Summary of a collection run across all configured sources."""

    leads: list[Lead] = field(default_factory=list)
    source_counts: dict[str, int] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)


def strip_html(raw_html: str) -> str:
    """Convert HTML snippet to clean plain text."""
    if not raw_html:
        return ""
    soup = BeautifulSoup(html.unescape(raw_html), "html.parser")
    return re.sub(r"\s+", " ", soup.get_text(" ", strip=True)).strip()


def get_xray_templates(track: str = "video") -> list[dict[str, str]]:
    """Return Google X-Ray search templates for the requested track."""
    return TUTOR_XRAY_TEMPLATES if track == "tutor" else XRAY_TEMPLATES


def get_serper_queries(track: str = "video") -> list[dict[str, str]]:
    """Return Serper free-tier compatible search queries for the requested track."""
    return TUTOR_SERPER_QUERIES if track == "tutor" else VIDEO_SERPER_QUERIES


def get_portal_links(track: str = "video") -> list[dict[str, str]]:
    """Return curated direct portal shortcuts for the requested track."""
    return TUTOR_PORTAL_LINKS if track == "tutor" else DIRECT_PORTAL_LINKS


def build_xray_links(track: str = "video") -> list[dict[str, str]]:
    """Build clickable Google X-Ray search URLs for fast human-verified sourcing."""
    links: list[dict[str, str]] = []
    for item in get_xray_templates(track):
        encoded = quote_plus(item["query"])
        tbs = item.get("freshness", "qdr:w")
        links.append(
            {
                "name": item["name"],
                "query": item["query"],
                "google_url": f"https://www.google.com/search?q={encoded}&tbs={tbs}",
            }
        )
    return links


def collect_remotive(
    session: requests.Session | None = None,
    queries: tuple[str, ...] | None = None,
    track: str = "video",
    max_age_days: int = 45,
) -> tuple[list[Lead], list[str]]:
    """Fetch remote jobs from Remotive's public API (https://remotive.com/api/remote-jobs)."""
    http = session or requests.Session()
    leads: list[Lead] = []
    warnings: list[str] = []
    active_queries = queries or TRACK_QUERIES.get(track, TRACK_QUERIES["video"])["remotive"]

    for idx, q in enumerate(active_queries):
        if idx > 0:
            time.sleep(0.5)
        try:
            resp = http.get(
                "https://remotive.com/api/remote-jobs",
                params={"search": q, "limit": 50},
                headers=DEFAULT_HEADERS,
                timeout=DEFAULT_TIMEOUT,
            )
            resp.raise_for_status()
            payload = resp.json()
        except Exception as exc:
            warnings.append(f"Remotive query '{q}' failed: {exc}")
            continue

        for job in payload.get("jobs", []):
            title = str(job.get("title", "")).strip()
            company = str(job.get("company_name", "Unknown")).strip()
            url = str(job.get("url", "")).strip()
            salary = str(job.get("salary", "")).strip()
            desc = strip_html(str(job.get("description", "")))
            loc = str(job.get("candidate_required_location", "Worldwide")).strip()
            pub = str(job.get("publication_date", "")).strip()
            if not title or not url:
                continue
            lead = Lead(
                source="remotive_api",
                title=title,
                company_or_creator=company,
                url=url,
                description=desc[:2000],
                location=loc or "Remote",
                pay_text=salary,
                published_at=pub,
                track=track,
                raw_meta={"job_type": job.get("job_type", ""), "category": job.get("category", "")},
            )
            leads.append(enrich_lead_classification(lead, max_age_days=max_age_days))

    return leads, warnings


def collect_jobicy(
    session: requests.Session | None = None,
    tags: tuple[str, ...] | None = None,
    track: str = "video",
    max_age_days: int = 45,
) -> tuple[list[Lead], list[str]]:
    """Fetch remote listings from Jobicy's public v2 API."""
    http = session or requests.Session()
    leads: list[Lead] = []
    warnings: list[str] = []
    active_tags = tags or TRACK_QUERIES.get(track, TRACK_QUERIES["video"])["jobicy"]

    for tag in active_tags:
        try:
            resp = http.get(
                "https://jobicy.com/api/v2/remote-jobs",
                params={"count": 50, "tag": tag},
                headers=DEFAULT_HEADERS,
                timeout=DEFAULT_TIMEOUT,
            )
            resp.raise_for_status()
            payload = resp.json()
        except Exception as exc:
            warnings.append(f"Jobicy tag '{tag}' failed: {exc}")
            continue

        for job in payload.get("jobs", []):
            title = str(job.get("jobTitle", "")).strip()
            company = str(job.get("companyName", "Unknown")).strip()
            url = str(job.get("url", "")).strip()
            desc = strip_html(str(job.get("jobDescription", "") or job.get("jobExcerpt", "")))
            loc = str(job.get("jobGeo", "Anywhere")).strip()
            pub = str(job.get("pubDate", "")).strip()
            s_min = job.get("annualSalaryMin") or job.get("salaryMin") or ""
            s_max = job.get("annualSalaryMax") or job.get("salaryMax") or ""
            curr = job.get("salaryCurrency") or ""
            pay_hint = ""
            if s_min or s_max:
                pay_hint = f"{curr} {s_min}-{s_max}".strip(" -")
            if not title or not url:
                continue
            lead = Lead(
                source="jobicy_api",
                title=title,
                company_or_creator=company,
                url=url,
                description=desc[:2000],
                location=loc or "Remote",
                pay_text=pay_hint,
                published_at=pub,
                track=track,
                raw_meta={"job_type": job.get("jobType", "")},
            )
            leads.append(enrich_lead_classification(lead, max_age_days=max_age_days))

    return leads, warnings


def collect_himalayas(
    session: requests.Session | None = None,
    queries: tuple[str, ...] | None = None,
    api_key: str = "",
    track: str = "video",
    max_age_days: int = 45,
) -> tuple[list[Lead], list[str]]:
    """Fetch remote jobs from Himalayas public API (/jobs/api/search) for India & Worldwide."""
    http = session or requests.Session()
    leads: list[Lead] = []
    warnings: list[str] = []
    headers = dict(DEFAULT_HEADERS)
    if api_key.strip():
        headers["Authorization"] = f"Bearer {api_key.strip()}"

    active_queries = queries or TRACK_QUERIES.get(track, TRACK_QUERIES["video"])["himalayas"]
    search_scopes = (
        {"country": "IN"},
        {"worldwide": "true"},
    )
    seen_urls: set[str] = set()
    for q in active_queries:
        for scope in search_scopes:
            params: dict[str, Any] = {"q": q, "page": 1, **scope}
            try:
                resp = http.get(
                    "https://himalayas.app/jobs/api/search",
                    params=params,
                    headers=headers,
                    timeout=DEFAULT_TIMEOUT,
                )
                resp.raise_for_status()
                payload = resp.json()
            except Exception as exc:
                warnings.append(f"Himalayas query '{q}' ({scope}) failed: {exc}")
                continue

            for job in payload.get("jobs", []):
                title = str(job.get("title", "")).strip()
                company = str(job.get("companyName", "Unknown")).strip()
                url = str(job.get("applicationLink") or job.get("guid") or "").strip()
                if not title or not url or url in seen_urls:
                    continue
                seen_urls.add(url)
                desc = strip_html(str(job.get("description", "") or job.get("excerpt", "")))
                min_sal = job.get("minSalary")
                max_sal = job.get("maxSalary")
                currency = job.get("currency") or "USD"
                pay_hint = ""
                if min_sal or max_sal:
                    pay_hint = f"{currency} {min_sal or ''}-{max_sal or ''}".strip(" -")
                pub_raw = job.get("pubDate", "")
                pub = str(pub_raw)
                if isinstance(pub_raw, (int, float)) and pub_raw > 0:
                    from datetime import datetime, timezone

                    pub = datetime.fromtimestamp(pub_raw, tz=timezone.utc).isoformat()
                locs = job.get("locationRestrictions") or []
                loc = ", ".join(str(x) for x in locs) if isinstance(locs, list) and locs else "Worldwide"
                lead = Lead(
                    source="himalayas_api",
                    title=title,
                    company_or_creator=company,
                    url=url,
                    description=desc[:2000],
                    location=loc,
                    pay_text=pay_hint,
                    published_at=pub,
                    track=track,
                    raw_meta={"employmentType": job.get("employmentType", "")},
                )
                leads.append(enrich_lead_classification(lead, max_age_days=max_age_days))

    return leads, warnings


def collect_reddit_rss(
    session: requests.Session | None = None,
    subreddits: tuple[str, ...] | None = None,
    reddit_username: str = "local_applicant",
    track: str = "video",
    max_age_days: int = 21,
) -> tuple[list[Lead], list[str]]:
    """Fetch public [Hiring]/[Task] posts via Reddit RSS with compliant User-Agent."""
    http = session or requests.Session()
    leads: list[Lead] = []
    warnings: list[str] = []
    active_subs = subreddits or TRACK_QUERIES.get(track, TRACK_QUERIES["video"])["reddit"]
    headers = {
        "User-Agent": f"python:tanishq-outreach-scout:v1.0 (by /u/{reddit_username})",
        "Accept": "application/atom+xml, application/rss+xml, application/xml",
    }

    for idx, sub in enumerate(active_subs):
        if idx > 0:
            time.sleep(2.2)
        rss_url = f"https://www.reddit.com/r/{sub}/new.rss"
        params = {"limit": 50}
        try:
            resp = http.get(rss_url, params=params, headers=headers, timeout=DEFAULT_TIMEOUT)
            resp.raise_for_status()
            root = ET.fromstring(resp.text)
        except Exception as exc:
            warnings.append(f"Reddit r/{sub} RSS skipped ({exc})")
            continue

        ns = {"atom": "http://www.w3.org/2005/Atom"}
        for entry in root.findall("atom:entry", ns):
            title_el = entry.find("atom:title", ns)
            link_el = entry.find("atom:link", ns)
            content_el = entry.find("atom:content", ns)
            updated_el = entry.find("atom:updated", ns)
            author_el = entry.find("atom:author/atom:name", ns)

            title = (title_el.text or "").strip() if title_el is not None else ""
            lower_title = title.lower()
            if not title or "[for hire]" in lower_title or "[offer]" in lower_title:
                continue
            if "[hiring]" not in lower_title and "hiring" not in lower_title and "[task]" not in lower_title:
                continue

            url = link_el.attrib.get("href", "").strip() if link_el is not None else ""
            body = strip_html(content_el.text or "") if content_el is not None else ""
            updated = (updated_el.text or "").strip() if updated_el is not None else ""
            author = (author_el.text or f"r/{sub} poster").strip() if author_el is not None else f"r/{sub}"

            lead = Lead(
                source=f"reddit_r_{sub}",
                title=title,
                company_or_creator=author,
                url=url,
                description=body[:2000],
                location="Remote",
                published_at=updated,
                track=track,
            )
            leads.append(enrich_lead_classification(lead, max_age_days=max_age_days))

    return leads, warnings


def collect_serper_xray(
    api_key: str,
    session: requests.Session | None = None,
    queries: list[dict[str, str]] | None = None,
    track: str = "video",
    num_per_query: int = 20,
    max_age_days: int = 30,
) -> tuple[list[Lead], list[str]]:
    """Run official Serper.dev Google Search API queries with pagination across public posts & boards."""
    if not api_key.strip():
        return [], ["SERPER_API_KEY not configured (skipped automated X-Ray API search)."]

    http = session or requests.Session()
    leads: list[Lead] = []
    warnings: list[str] = []
    items = queries or get_serper_queries(track)
    pages = max(1, min(3, (num_per_query + 9) // 10))
    seen_links: set[str] = set()

    for item in items:
        for page in range(1, pages + 1):
            try:
                resp = http.post(
                    "https://google.serper.dev/search",
                    headers={
                        "X-API-KEY": api_key.strip(),
                        "Content-Type": "application/json",
                    },
                    json={
                        "q": item["query"],
                        "gl": "in",
                        "hl": "en",
                        "num": 10,
                        "page": page,
                        "tbs": item.get("freshness", "qdr:m"),
                    },
                    timeout=DEFAULT_TIMEOUT,
                )
                resp.raise_for_status()
                payload = resp.json()
            except Exception as exc:
                warnings.append(f"Serper query '{item['name']}' p{page} failed: {exc}")
                break

            organic = payload.get("organic", [])
            if not organic:
                break

            for res in organic:
                title = str(res.get("title", "")).strip()
                link = str(res.get("link", "")).strip()
                if not title or not link or link in seen_links:
                    continue
                seen_links.add(link)
                snippet = str(res.get("snippet", "")).strip()
                attrs = res.get("attributes")
                extra = " ".join(f"{k}: {v}" for k, v in attrs.items()) if isinstance(attrs, dict) else ""
                full_snippet = f"{snippet} {extra}".strip()
                date_str = str(res.get("date", "")).strip()

                from .paid_filter import FOREIGN_LOCKED_TERMS

                title_lower = title.lower()
                has_foreign_lock = any(term in title_lower for term in FOREIGN_LOCKED_TERMS) and not any(
                    ok in title_lower for ok in ("india", "worldwide", "anywhere", "global")
                )
                loc = title if has_foreign_lock else "India / Remote"
                lead = Lead(
                    source=f"xray:{item['name'][:32]}",
                    title=title,
                    company_or_creator=_infer_company_from_title_or_url(title, link),
                    url=link,
                    description=full_snippet,
                    location=loc,
                    published_at=date_str,
                    track=track,
                )
                leads.append(enrich_lead_classification(lead, max_age_days=max_age_days))

            if len(organic) < 8:
                break

    return leads, warnings


def collect_google_cse(
    api_key: str,
    cx: str,
    session: requests.Session | None = None,
    queries: list[dict[str, str]] | None = None,
    track: str = "video",
    max_age_days: int = 30,
) -> tuple[list[Lead], list[str]]:
    """Run official Google Custom Search JSON API queries when configured."""
    if not api_key.strip() or not cx.strip():
        return [], ["GOOGLE_CSE_API_KEY / GOOGLE_CSE_CX not configured (skipped Google CSE)."]

    http = session or requests.Session()
    leads: list[Lead] = []
    warnings: list[str] = []
    items = queries or get_xray_templates(track)

    for item in items:
        try:
            resp = http.get(
                "https://www.googleapis.com/customsearch/v1",
                params={
                    "key": api_key.strip(),
                    "cx": cx.strip(),
                    "q": item["query"],
                    "num": 10,
                    "dateRestrict": "w2",
                },
                timeout=DEFAULT_TIMEOUT,
            )
            resp.raise_for_status()
            payload = resp.json()
        except Exception as exc:
            warnings.append(f"Google CSE query '{item['name']}' failed: {exc}")
            continue

        for res in payload.get("items", []):
            title = str(res.get("title", "")).strip()
            link = str(res.get("link", "")).strip()
            snippet = str(res.get("snippet", "")).strip()
            if not title or not link:
                continue
            lead = Lead(
                source=f"gcse:{item['name'][:32]}",
                title=title,
                company_or_creator=_infer_company_from_title_or_url(title, link),
                url=link,
                description=snippet,
                location="India / Remote",
                track=track,
            )
            leads.append(enrich_lead_classification(lead, max_age_days=max_age_days))

    return leads, warnings


def collect_youtube_creators(
    api_key: str,
    session: requests.Session | None = None,
    queries: tuple[str, ...] = (
        "indian tech podcast",
        "startup founder india youtube",
        "personal finance india creator",
        "documentary storytelling youtube",
        "saas founder podcast",
    ),
    min_subs: int = 15_000,
    max_subs: int = 600_000,
) -> tuple[list[Lead], list[str]]:
    """Find active mid-sized YouTube creators with public emails in channel descriptions.

    Uses only the official YouTube Data API v3; never bypasses CAPTCHAs.
    """
    if not api_key.strip():
        return [], ["YOUTUBE_API_KEY not configured (skipped YouTube creator outreach scan)."]

    http = session or requests.Session()
    leads: list[Lead] = []
    warnings: list[str] = []
    seen_channel_ids: list[str] = []

    for q in queries:
        try:
            resp = http.get(
                "https://www.googleapis.com/youtube/v3/search",
                params={
                    "key": api_key.strip(),
                    "part": "snippet",
                    "type": "channel",
                    "q": q,
                    "maxResults": 25,
                    "regionCode": "IN",
                },
                timeout=DEFAULT_TIMEOUT,
            )
            resp.raise_for_status()
            for item in resp.json().get("items", []):
                cid = item.get("snippet", {}).get("channelId") or item.get("id", {}).get("channelId")
                if cid and cid not in seen_channel_ids:
                    seen_channel_ids.append(cid)
        except Exception as exc:
            warnings.append(f"YouTube search '{q}' failed: {exc}")

    # Batch fetch channel details (50 per API request) to read descriptions & subscriber counts.
    for start in range(0, len(seen_channel_ids), 50):
        batch = seen_channel_ids[start : start + 50]
        try:
            resp = http.get(
                "https://www.googleapis.com/youtube/v3/channels",
                params={
                    "key": api_key.strip(),
                    "part": "snippet,statistics",
                    "id": ",".join(batch),
                },
                timeout=DEFAULT_TIMEOUT,
            )
            resp.raise_for_status()
            items = resp.json().get("items", [])
        except Exception as exc:
            warnings.append(f"YouTube channels fetch failed: {exc}")
            continue

        for ch in items:
            stats = ch.get("statistics", {})
            if stats.get("hiddenSubscriberCount"):
                continue
            try:
                subs = int(stats.get("subscriberCount", 0))
            except (TypeError, ValueError):
                continue
            if subs < min_subs or subs > max_subs:
                continue

            snippet = ch.get("snippet", {})
            desc = str(snippet.get("description", "")).strip()
            emails = extract_public_emails(desc)
            if not emails:
                continue

            ch_title = str(snippet.get("title", "Creator")).strip()
            cid = str(ch.get("id", "")).strip()
            lead = Lead(
                source="youtube_api_creator",
                title=f"Paid Retainer / Per-Video Editor Pitch — {ch_title} ({subs:,} subs)",
                company_or_creator=ch_title,
                url=f"https://www.youtube.com/channel/{cid}",
                description=f"YouTube channel ({subs:,} subscribers). Public bio: {desc[:1200]}",
                location="Remote",
                contact_email=emails[0],
                pay_text="Creator retainer / per-video pitch (confirm paid rate)",
                pay_status="CONFIRMED_PAID",
                pay_reason="Mid-sized monetized creator pitch for paid retainer/per-video editing",
                apply_channel="email",
                raw_meta={"subscribers": subs, "channel_id": cid},
            )
            leads.append(lead)

    return leads, warnings


def import_csv_leads(csv_path: Path, track: str = "video", max_age_days: int = 45) -> list[Lead]:
    """Import leads from a user-exported or curated CSV file."""
    if not csv_path.exists():
        raise FileNotFoundError(f"CSV file not found: {csv_path}")

    leads: list[Lead] = []
    with csv_path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            norm = {k.strip().lower(): (v or "").strip() for k, v in row.items() if k}
            title = (
                norm.get("title")
                or norm.get("role")
                or norm.get("job title")
                or norm.get("position")
                or ""
            )
            company = (
                norm.get("company")
                or norm.get("company_or_creator")
                or norm.get("organization")
                or norm.get("creator")
                or "Unknown"
            )
            url = norm.get("url") or norm.get("link") or norm.get("apply_url") or ""
            desc = norm.get("description") or norm.get("details") or norm.get("notes") or ""
            pay = norm.get("pay") or norm.get("stipend") or norm.get("salary") or norm.get("pay_text") or ""
            email = norm.get("email") or norm.get("contact_email") or ""
            loc = norm.get("location") or "India / Remote"
            pub = norm.get("published_at") or norm.get("date") or ""
            source = norm.get("source") or f"csv:{csv_path.name}"

            if not title and not desc and not url:
                continue
            default_title = "Online Tutor / LaTeX / SME Role" if track == "tutor" else "Video Editing Role"
            lead = Lead(
                source=source,
                title=title or default_title,
                company_or_creator=company,
                url=url,
                description=desc,
                location=loc,
                contact_email=email,
                pay_text=pay,
                published_at=pub,
                track=track,
            )
            leads.append(enrich_lead_classification(lead, max_age_days=max_age_days))
    return leads


def import_text_leads(
    raw_text: str,
    source: str = "pasted_notes",
    track: str = "video",
    max_age_days: int = 45,
) -> list[Lead]:
    """Parse pasted blocks of LinkedIn posts or job descriptions separated by blank lines or '---'."""
    blocks = [b.strip() for b in re.split(r"\n\s*---+\s*\n|\n{2,}", raw_text or "") if b.strip()]
    leads: list[Lead] = []
    url_re = re.compile(r"https?://[^\s<>)\"']+")

    for block in blocks:
        lines = [ln.strip() for ln in block.splitlines() if ln.strip()]
        if not lines:
            continue
        urls = url_re.findall(block)
        emails = extract_public_emails(block)
        title = lines[0][:120]
        lead = Lead(
            source=source,
            title=title,
            company_or_creator=_infer_company_from_title_or_url(title, urls[0] if urls else ""),
            url=urls[0] if urls else "",
            description=block,
            contact_email=emails[0] if emails else "",
            track=track,
        )
        leads.append(enrich_lead_classification(lead, max_age_days=max_age_days))
    return leads


def _infer_company_from_title_or_url(title: str, url: str) -> str:
    """Extract a clean company/person label from a search result title or URL."""
    for sep in (" - ", " | ", " at ", " on LinkedIn:"):
        if sep in title:
            parts = [p.strip() for p in title.split(sep) if p.strip()]
            if len(parts) >= 2:
                return parts[0] if "LinkedIn" in sep else parts[1][:60]
    m = re.search(r"linkedin\.com/(?:in|company|posts)/([^/?#]+)", url, re.IGNORECASE)
    if m:
        return m.group(1).replace("-", " ").title()[:50]
    return "Hiring Team"


def run_all_collectors(config: dict[str, Any], track: str = "video") -> CollectorReport:
    """Run all enabled sanctioned collectors for the specified track."""
    report = CollectorReport()
    max_age = int(config.get("max_age_days", 45))
    session = requests.Session()

    collectors: list[tuple[str, Any]] = [
        ("remotive_api", lambda: collect_remotive(session=session, track=track, max_age_days=max_age)),
        ("jobicy_api", lambda: collect_jobicy(session=session, track=track, max_age_days=max_age)),
        (
            "himalayas_api",
            lambda: collect_himalayas(
                session=session,
                api_key=str(config.get("himalayas_api_key", "")),
                track=track,
                max_age_days=max_age,
            ),
        ),
        (
            "reddit_rss",
            lambda: collect_reddit_rss(
                session=session,
                reddit_username=str(config.get("reddit_username", "local_applicant")),
                track=track,
                max_age_days=min(max_age, 30),
            ),
        ),
    ]

    serper_key = str(config.get("serper_api_key", "")).strip()
    if serper_key:
        collectors.append(
            (
                "serper_xray",
                lambda: collect_serper_xray(api_key=serper_key, session=session, track=track, max_age_days=max_age),
            )
        )

    cse_key = str(config.get("google_cse_api_key", "")).strip()
    cse_cx = str(config.get("google_cse_cx", "")).strip()
    if cse_key and cse_cx:
        collectors.append(
            (
                "google_cse",
                lambda: collect_google_cse(
                    api_key=cse_key, cx=cse_cx, session=session, track=track, max_age_days=max_age
                ),
            )
        )

    yt_key = str(config.get("youtube_api_key", "")).strip()
    if yt_key and track == "video":
        collectors.append(("youtube_api", lambda: collect_youtube_creators(api_key=yt_key, session=session)))

    for name, fn in collectors:
        found, warns = fn()
        report.leads.extend(found)
        report.source_counts[name] = len(found)
        report.warnings.extend(warns)

    return report
