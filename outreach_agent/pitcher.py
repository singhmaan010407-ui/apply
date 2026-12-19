"""Tailored pitch generator with optional Claude AI customization and fast template fallback."""

from __future__ import annotations

import json
import shutil
import subprocess
from typing import Any

import requests

from .models import ApplicantProfile, Lead, PortfolioProject
from .portfolio_profile import match_lead_to_project, match_tutor_lead_to_specialty

ROLE_HOOKS: dict[str, str] = {
    "talking_head": "high-retention talking-head pacing, clean 3D/motion callouts, and sharp sound design",
    "reels_shorts": "fast-hook vertical Reels/Shorts pacing, kinetic captions, and tactile mixed-media polish",
    "music_video": "rhythm-locked montage, analog/CRT texture direction, and expressive lyric typography",
    "motion_3d": "After Effects motion design, compositing, and smooth 2.5D/3D visual flow",
    "agency_brand": "commercial montage, kinetic typography, and quick turnaround across ad variations",
    "general": "clean narrative pacing, kinetic typography, color grading, and Premiere/After Effects/Resolve craft",
    "tutor_k10": "clear, concept-first 1:1 and batch teaching across any Class 1-10 subject (Math, Science, English, Social Studies) for CBSE/ICSE/State boards",
    "question_paper_sme": "structured Class 1-10 question paper setting, competency-based MCQs, and clean step-by-step marking schemes",
    "latex_typesetting": "clean mathematical/scientific typesetting in LaTeX (amsmath, TikZ diagrams, Overleaf, PDF/Beamer layouts)",
    "ai_stem_eval": "careful multi-step STEM solution verification, rubric-aligned feedback, and clean LaTeX math formatting",
    "academic_general": "online tutoring up to Class 10, question-paper creation with answer keys, and remote LaTeX document typesetting",
}


def clamp_linkedin_note(text: str, limit: int = 300) -> str:
    """Ensure LinkedIn connection invitation notes stay strictly within 300 characters."""
    clean = " ".join(text.split()).strip()
    if len(clean) <= limit:
        return clean
    trimmed = clean[: limit - 3].rsplit(" ", 1)[0].rstrip(" ,.;:-")
    return f"{trimmed}..."


def build_template_pitch(lead: Lead, profile: ApplicantProfile, project: PortfolioProject, role_kind: str) -> dict[str, str]:
    """Generate deterministic, role-matched outreach assets for the active track."""
    org = lead.company_or_creator.strip() or "your team"
    if org.lower() in {"unknown", "hiring team"}:
        greeting = "Hi there,"
        org_ref = "your team"
    else:
        greeting = f"Hi {org} team,"
        org_ref = org

    hook = ROLE_HOOKS.get(role_kind, ROLE_HOOKS["general"])
    if profile.track == "tutor" or lead.track == "tutor":
        pay_line = ""
        if lead.pay_status == "NEEDS_PAY_CHECK":
            pay_line = "\nCould you also confirm the hourly/per-paper rate or monthly stipend for this remote role?"
        elif lead.pay_text and any(ch.isdigit() for ch in lead.pay_text):
            pay_line = f"\nI noticed the listed compensation ({lead.pay_text}) and I'm available for paid remote sessions or project work."
        else:
            pay_line = "\nI'm applying for this paid remote tutoring / academic SME opportunity."

        sample_line = (
            f"\nSample work / profile: {profile.portfolio_url}"
            if profile.portfolio_url
            else "\nI'd be happy to send sample compiled LaTeX question papers or deliver a quick 5-minute demo explanation."
        )
        email_subject = f"Paid Online Tutor / LaTeX & SME Application — {lead.title[:54]} | {profile.name}"
        email_body = (
            f"{greeting}\n\n"
            f"I'm {profile.name}, currently pursuing my Bachelor's degree, and I teach Class 1-10 students (any subject), "
            f"design original exam question papers with step-by-step solutions, and typeset technical documents in LaTeX.\n\n"
            f"For your \"{lead.title}\" opening at {org_ref}, my strongest match is {hook} ({project.title})."
            f"{sample_line}"
            f"{pay_line}\n\n"
            f"Available immediately for remote classes, test creation, or LaTeX tasks.\n\n"
            f"Best regards,\n"
            f"{profile.name}\n"
            f"{profile.email}"
        ).replace("\n\n\n", "\n\n")

        raw_note = (
            f"Hi {org_ref} — saw your opening ({lead.title[:44]}). Pursuing Bachelor's; "
            f"teach Class 1-10 (all subjects), make question papers & typeset LaTeX docs. "
            f"Happy to share samples or a quick demo!"
        )
        linkedin_note = clamp_linkedin_note(raw_note, limit=300)

        short_pitch = (
            f"Hi {org_ref}! I'm {profile.name} (pursuing Bachelor's). For \"{lead.title}\", I handle {hook}. "
            f"I teach up to Class 10 (any subject), build exam papers with answer keys, and format documents in LaTeX. "
            f"Available for paid remote work—happy to share samples or a quick demo!"
        )
        return {
            "email_subject": email_subject,
            "email_body": email_body,
            "linkedin_note": linkedin_note,
            "short_pitch": short_pitch,
        }

    pay_line = ""
    if lead.pay_status == "NEEDS_PAY_CHECK":
        pay_line = "\nCould you also share the monthly stipend or per-video pay range for this role?"
    elif lead.pay_text and any(ch.isdigit() for ch in lead.pay_text):
        pay_line = f"\nI noticed the listed compensation ({lead.pay_text}) and I'm ready for a paid internship or ongoing editing role."
    else:
        pay_line = "\nI'm excited to apply for this paid video editing / motion opportunity."

    email_subject = f"Paid Video Editor Application — {lead.title[:58]} | {profile.name}"
    email_body = (
        f"{greeting}\n\n"
        f"I'm {profile.name}, a video editor & motion designer working in Premiere Pro, After Effects, and DaVinci Resolve.\n\n"
        f"For your \"{lead.title}\" opening at {org_ref}, my style matches {hook}. "
        f"In particular, check out \"{project.title}\" ({project.category}) on my portfolio:\n"
        f"{profile.portfolio_url}\n"
        f"{pay_line}\n\n"
        f"Available immediately for a quick test cut or call.\n\n"
        f"Best,\n"
        f"{profile.name}\n"
        f"{profile.email}"
    ).replace("\n\n\n", "\n\n")

    raw_note = (
        f"Hi {org_ref} — saw your video editing opening ({lead.title[:48]}). "
        f"I edit Premiere/AE/Resolve reels & talking-head cuts (see '{project.title}' at {profile.portfolio_url}). "
        f"Would love to connect!"
    )
    linkedin_note = clamp_linkedin_note(raw_note, limit=300)

    short_pitch = (
        f"Hi {org_ref}! I'm {profile.name} (Premiere Pro, After Effects, DaVinci Resolve). "
        f"For \"{lead.title}\", I specialize in {hook}. "
        f"Relevant piece: \"{project.title}\" on my portfolio: {profile.portfolio_url}. "
        f"Available immediately for paid work—happy to share a quick sample!"
    )

    return {
        "email_subject": email_subject,
        "email_body": email_body,
        "linkedin_note": linkedin_note,
        "short_pitch": short_pitch,
    }


def _try_claude_tailor(
    lead: Lead,
    profile: ApplicantProfile,
    project: PortfolioProject,
    anthropic_api_key: str = "",
    use_claude_cli: bool = False,
) -> dict[str, str] | None:
    """Optionally polish a pitch using Claude API or local `claude -p` CLI."""
    role_desc = (
        "online tutoring (Class 1-10 any subject), question paper creation, SME, or remote LaTeX typesetting"
        if profile.track == "tutor"
        else "video-editing / motion design internship"
    )
    prompt = (
        f"Write concise, high-reply {role_desc} application copy in JSON with keys: "
        "email_subject, email_body, linkedin_note (<=290 chars), short_pitch (<=450 chars).\n"
        f"Applicant: {profile.name} ({profile.email}), Portfolio/Sample: {profile.portfolio_url or 'Available on request'}\n"
        f"Toolkit/Qualifications: {profile.capabilities}\n"
        f"Matched Focus: {project.title} — {project.desc}\n"
        f"Target Role: {lead.title} at {lead.company_or_creator}\n"
        f"Pay Info: {lead.pay_text or 'Confirm paid stipend/rate'}\n"
        f"Description: {lead.description[:600]}\n"
        "Return ONLY valid JSON."
    )

    if anthropic_api_key.strip():
        try:
            resp = requests.post(
                "https://api.anthropic.com/v1/messages",
                headers={
                    "x-api-key": anthropic_api_key.strip(),
                    "anthropic-version": "2023-06-01",
                    "content-type": "application/json",
                },
                json={
                    "model": "claude-sonnet-4-20250514",
                    "max_tokens": 500,
                    "messages": [{"role": "user", "content": prompt}],
                },
                timeout=20,
            )
            resp.raise_for_status()
            text = resp.json()["content"][0]["text"]
            return _parse_pitch_json(text)
        except Exception:
            return None

    if use_claude_cli and shutil.which("claude"):
        try:
            proc = subprocess.run(
                ["claude", "-p", prompt],
                capture_output=True,
                text=True,
                timeout=30,
                check=False,
            )
            if proc.returncode == 0 and proc.stdout.strip():
                return _parse_pitch_json(proc.stdout)
        except Exception:
            return None

    return None


def _parse_pitch_json(raw: str) -> dict[str, str] | None:
    """Extract JSON pitch object from model text response."""
    cleaned = raw.strip()
    if "```" in cleaned:
        parts = cleaned.split("```")
        for chunk in parts:
            c = chunk.lstrip("json").strip()
            if c.startswith("{"):
                cleaned = c
                break
    try:
        data: dict[str, Any] = json.loads(cleaned)
    except Exception:
        return None
    required = ("email_subject", "email_body", "linkedin_note", "short_pitch")
    if not all(isinstance(data.get(k), str) and data[k].strip() for k in required):
        return None
    data["linkedin_note"] = clamp_linkedin_note(data["linkedin_note"], 300)
    return {k: str(data[k]).strip() for k in required}


def tailor_lead(
    lead: Lead,
    profile: ApplicantProfile,
    anthropic_api_key: str = "",
    use_claude_cli: bool = False,
) -> Lead:
    """Attach role classification, best capability/reel match, and ready-to-send outreach copy."""
    if profile.track == "tutor" or lead.track == "tutor":
        role_kind, project = match_tutor_lead_to_specialty(lead.title, lead.description, profile)
    else:
        role_kind, project = match_lead_to_project(lead.title, lead.description, profile)
    lead.role_kind = role_kind
    lead.matched_project = project.title

    pitches = None
    if anthropic_api_key.strip() or use_claude_cli:
        pitches = _try_claude_tailor(
            lead,
            profile,
            project,
            anthropic_api_key=anthropic_api_key,
            use_claude_cli=use_claude_cli,
        )

    if not pitches:
        pitches = build_template_pitch(lead, profile, project, role_kind)

    lead.email_subject = pitches["email_subject"]
    lead.email_body = pitches["email_body"]
    lead.linkedin_note = pitches["linkedin_note"]
    lead.short_pitch = pitches["short_pitch"]
    return lead
