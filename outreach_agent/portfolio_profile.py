"""Portfolio loader and role-to-reel matcher backed by the live index.html."""

from __future__ import annotations

import html
import json
from pathlib import Path
import re

from .models import ApplicantProfile, PortfolioProject

DEFAULT_PORTFOLIO_URL = "https://gogutroon-droid.github.io/tanishq-cmd/"
DEFAULT_INDEX_PATH = Path(__file__).resolve().parent.parent / "index.html"
DEFAULT_TUTOR_PROFILE_PATH = Path(__file__).resolve().parent / "tutor_profile.json"

PROJECT_KEYWORDS: dict[str, tuple[str, ...]] = {
    "Talking Head Video Example": (
        "talking head",
        "youtube",
        "founder",
        "podcast",
        "retention",
        "saas",
        "education",
        "coach",
        "course",
        "explainer",
        "ugc",
        "reels",
        "shorts",
        "infographic",
    ),
    "Metro Nocturne": (
        "music video",
        "crt",
        "analog",
        "hip hop",
        "rap",
        "indie",
        "artist",
        "beat",
        "cinematic",
        "vfx",
    ),
    "Creative Collage": (
        "collage",
        "mixed media",
        "stop motion",
        "agency",
        "d2c",
        "fashion",
        "social media",
        "reels",
        "tiktok",
        "creative",
    ),
    "Multidisciplinary Reel": (
        "ai",
        "fintech",
        "startup",
        "promo",
        "studio",
        "multidisciplinary",
        "commercial",
        "product",
        "motion",
    ),
    "Lyrical Romance": (
        "lyric",
        "anime",
        "webtoon",
        "illustration",
        "music",
        "song",
        "label",
    ),
    "Crimson Resonance": (
        "3d",
        "blender",
        "luxury",
        "high fashion",
        "compositor",
        "audio",
        "sound",
    ),
    "Minimalist Identity": (
        "brand",
        "identity",
        "typography",
        "kinetic",
        "minimalist",
        "swiss",
        "graphic",
    ),
}

ROLE_PATTERNS: list[tuple[str, tuple[str, ...], str]] = [
    (
        "talking_head",
        (
            "talking head",
            "youtube",
            "podcast",
            "founder",
            "retention",
            "explainer",
            "edtech",
            "course",
            "saas",
            "long form",
            "long-form",
        ),
        "Talking Head Video Example",
    ),
    (
        "reels_shorts",
        (
            "reel",
            "reels",
            "shorts",
            "short-form",
            "short form",
            "tiktok",
            "instagram",
            "ugc",
            "performance marketing",
            "ad creative",
            "meta ads",
        ),
        "Creative Collage",
    ),
    (
        "music_video",
        ("music video", "lyric", "artist", "song", "record label", "rap", "indie"),
        "Metro Nocturne",
    ),
    (
        "motion_3d",
        ("after effects", "motion graphics", "3d", "blender", "cinema 4d", "compositing", "vfx"),
        "Crimson Resonance",
    ),
    (
        "agency_brand",
        ("agency", "brand", "commercial", "startup", "d2c", "marketing", "product"),
        "Multidisciplinary Reel",
    ),
]


def _extract_js_field(block: str, key: str) -> str:
    """Extract a single- or double-quoted JS object property value from a snippet."""
    pattern = re.compile(
        rf"\b{re.escape(key)}\s*:\s*(['\"])((?:\\.|(?!\1).)*)\1",
        re.DOTALL,
    )
    match = pattern.search(block)
    if not match:
        return ""
    raw = match.group(2).replace("\\'", "'").replace('\\"', '"')
    return html.unescape(re.sub(r"\s+", " ", raw)).strip()


def load_portfolio_profile(
    index_path: Path | None = None,
    portfolio_url: str = DEFAULT_PORTFOLIO_URL,
) -> ApplicantProfile:
    """Load applicant details and showcase projects from index.html."""
    target = index_path or DEFAULT_INDEX_PATH
    name = "Akanksha Sinha"
    email = "so.akanksha30@gmail.com"
    headline = "Video Editing & Cinematic Direction"
    bio = (
        "Video editor and motion designer specializing in high-retention talking-head edits, "
        "short-form Reels/Shorts, kinetic typography, and commercial montage."
    )
    toolkit = "DaVinci Resolve Studio · Premiere Pro · After Effects · Mocha Pro · DeHancer Pro"
    capabilities = "Commercial Montage · Retention Pacing · Kinetic Typography · 2.5D Parallax · Color Grading"
    projects: list[PortfolioProject] = []

    if target.exists():
        content = target.read_text(encoding="utf-8", errors="replace")
        sec_match = re.search(r"const SECTIONS_DATA = \[(.*?)\];", content, re.DOTALL)
        if sec_match:
            array_body = sec_match.group(1)
            blocks = re.split(r"\n\s*//\s*\d+:", array_body)
            for idx, block in enumerate(blocks):
                sec_type = _extract_js_field(block, "type")
                if sec_type == "project":
                    title = _extract_js_field(block, "title")
                    if title:
                        projects.append(
                            PortfolioProject(
                                index=len(projects) + 1,
                                title=title,
                                category=_extract_js_field(block, "category"),
                                tools=_extract_js_field(block, "tools"),
                                desc=_extract_js_field(block, "desc"),
                                role=_extract_js_field(block, "role"),
                                duration=_extract_js_field(block, "duration"),
                                keywords=PROJECT_KEYWORDS.get(title, ()),
                            )
                        )
                elif sec_type == "about":
                    parsed_email = _extract_js_field(block, "email")
                    parsed_bio = _extract_js_field(block, "bio")
                    parsed_tools = _extract_js_field(block, "tools")
                    parsed_caps = _extract_js_field(block, "capabilities")
                    parsed_meta = _extract_js_field(block, "meta")
                    if parsed_email:
                        email = parsed_email
                    if parsed_bio:
                        bio = parsed_bio
                    if parsed_tools:
                        toolkit = parsed_tools
                    if parsed_caps:
                        capabilities = parsed_caps
                    if parsed_meta and "—" in parsed_meta:
                        name = parsed_meta.split("—", 1)[0].strip()

        title_match = re.search(r"<title>(.*?)</title>", content, re.IGNORECASE | re.DOTALL)
        if title_match:
            page_title = html.unescape(title_match.group(1)).strip()
            if "·" in page_title:
                headline = page_title.split("·", 1)[1].strip()

    if not projects:
        projects = [
            PortfolioProject(
                index=1,
                title="Talking Head Video Example",
                category="High-Retention Talking Head & 3D Infographics",
                tools="Premiere Pro, DaVinci Resolve, After Effects",
                desc="High-impact narrative pacing for founder storytelling, 3D animated growth diagrams, and retention typography.",
                role="Lead Editor & Motion Director",
                duration="00:33",
                keywords=PROJECT_KEYWORDS["Talking Head Video Example"],
            ),
            PortfolioProject(
                index=2,
                title="Metro Nocturne",
                category="Cinematic Music Video & CRT Lyric Flow",
                tools="Premiere Pro, DaVinci Resolve, Analog CRT Emulation",
                desc="Surrealist music video direction fusing 90s CRT analog aesthetics with nocturnal cinematography.",
                role="Director & Visual Effects Editor",
                duration="00:39",
                keywords=PROJECT_KEYWORDS["Metro Nocturne"],
            ),
            PortfolioProject(
                index=3,
                title="Creative Collage",
                category="Mixed-Media Stop-Motion & Stippled Animation",
                tools="Photoshop, After Effects, Premiere Pro",
                desc="Tactile mixed-media: handcrafted linen paper textures, stop-motion, and kinetic graphic identity.",
                role="Creative Director & Mixed-Media Animator",
                duration="00:05",
                keywords=PROJECT_KEYWORDS["Creative Collage"],
            ),
            PortfolioProject(
                index=4,
                title="Multidisciplinary Reel",
                category="Studio Motion & AI Interface Direction",
                tools="Cinema 4D, After Effects, Premiere Pro",
                desc="Studio hardware cinematography, glowing conversational AI interfaces, isometric typography grids, and audio visualizers.",
                role="Motion Designer & Offline Editor",
                duration="00:07",
                keywords=PROJECT_KEYWORDS["Multidisciplinary Reel"],
            ),
            PortfolioProject(
                index=5,
                title="Lyrical Romance",
                category="Webtoon Animation & Kinetic Lyric Typography",
                tools="Clip Studio Paint, Premiere Pro, After Effects",
                desc="Watercolor illustration paired with modern minimalist kinetic typography synced to lyrical emotion.",
                role="Lead Editor & Typographer",
                duration="00:30",
                keywords=PROJECT_KEYWORDS["Lyrical Romance"],
            ),
            PortfolioProject(
                index=6,
                title="Crimson Resonance",
                category="3D Motion & Audio Interface Art",
                tools="Blender 3D, After Effects, DaVinci Resolve",
                desc="High-fashion 3D motion art and custom audio playback visuals.",
                role="3D Artist & Compositor",
                duration="00:24",
                keywords=PROJECT_KEYWORDS["Crimson Resonance"],
            ),
            PortfolioProject(
                index=7,
                title="Minimalist Identity",
                category="Swiss Graphic Motion & Identity Direction",
                tools="After Effects, Illustrator, Premiere Pro",
                desc="Editorial brand identity reveal and bold Swiss kinetic typography.",
                role="Brand Motion Designer",
                duration="00:11",
                keywords=PROJECT_KEYWORDS["Minimalist Identity"],
            ),
        ]

    return ApplicantProfile(
        name=name,
        email=email,
        portfolio_url=portfolio_url,
        headline=headline,
        bio=bio,
        toolkit=toolkit,
        capabilities=capabilities,
        projects=projects,
    )


def match_lead_to_project(
    title: str,
    description: str,
    profile: ApplicantProfile,
) -> tuple[str, PortfolioProject]:
    """Classify role niche and select the best-matching showcase project."""
    haystack = f"{title} {description}".lower()
    available_by_title = {p.title: p for p in profile.projects}

    best_kind = "general"
    best_title = profile.projects[0].title
    best_score = 0

    for role_kind, terms, default_proj in ROLE_PATTERNS:
        score = sum(1 for term in terms if term in haystack)
        if score > best_score:
            best_score = score
            best_kind = role_kind
            best_title = default_proj

    # Refine project choice using fine-grained project keyword hits.
    proj_best_score = 0
    for proj in profile.projects:
        kw_score = sum(1 for kw in proj.keywords if kw in haystack)
        if kw_score > proj_best_score:
            proj_best_score = kw_score
            best_title = proj.title

    chosen = available_by_title.get(best_title, profile.projects[0])
    return best_kind, chosen


TUTOR_SPECIALTY_RULES: list[tuple[str, tuple[str, ...], str]] = [
    (
        "latex_typesetting",
        (
            "latex",
            "tikz",
            "overleaf",
            "typeset",
            "typesetting",
            "mathtype",
            "equation typing",
            "premedia",
            "beamer",
            "tex ",
            ".tex",
            "scientific document",
        ),
        "LaTeX & TikZ Typesetting",
    ),
    (
        "question_paper_sme",
        (
            "question paper",
            "test paper",
            "mock test",
            "mcq",
            "answer key",
            "subject matter expert",
            "sme",
            "content developer",
            "curriculum",
            "solution writer",
            "textbook",
            "assessment",
        ),
        "Question Papers & Solutions",
    ),
    (
        "ai_stem_eval",
        (
            "ai trainer",
            "outlier",
            "alignerr",
            "dataannotation",
            "llm",
            "annotation",
            "stem evaluator",
            "math evaluation",
            "rubric",
        ),
        "STEM Evaluation & AI Training",
    ),
    (
        "tutor_k10",
        (
            "tutor",
            "teach",
            "teacher",
            "doubt",
            "class 10",
            "class 9",
            "class 8",
            "k-10",
            "k10",
            "cbse",
            "icse",
            "ncert",
            "homework",
            "mentor",
        ),
        "Class 1-10 Online Tutoring",
    ),
]


def load_tutor_profile(profile_path: Path | None = None) -> ApplicantProfile:
    """Load Tarun's online tutoring, question-paper, and LaTeX applicant profile."""
    target = profile_path or DEFAULT_TUTOR_PROFILE_PATH
    data: dict[str, str] = {}
    if target.exists():
        data = json.loads(target.read_text(encoding="utf-8"))

    name = data.get("name", "Tarun").strip() or "Tarun"
    email = data.get("email", "tarun2025@students.sau.ac.in").strip() or "tarun2025@students.sau.ac.in"
    qualification = data.get("qualification", "Pursuing Bachelor's degree").strip()
    subjects = data.get(
        "subjects",
        "Class 1-10 All Subjects (Mathematics, Science, English, Social Science)",
    ).strip()
    boards = data.get("boards", "CBSE, ICSE, State Boards, Foundation").strip()
    skills = data.get(
        "skills",
        "Online 1:1 & Batch Tutoring · Question Paper Design & Step-by-Step Solutions · LaTeX & TikZ Typesetting",
    ).strip()
    sample_url = data.get("sample_url", "").strip()

    projects = [
        PortfolioProject(
            index=1,
            title="Class 1-10 Online Tutoring",
            category=f"{subjects} ({boards})",
            tools="Live Digital Whiteboard, Pen/Tablet Workflow, Bilingual English/Hindi Clarity",
            desc=f"{qualification}. Concept-first live 1:1 and small-batch tutoring through Class 10 across any core school subject.",
            role="Online Tutor / Doubt Solver",
            duration="Flexible Remote",
        ),
        PortfolioProject(
            index=2,
            title="Question Papers & Solutions",
            category="CBSE / ICSE Mock Tests, MCQs, Answer Keys & Marking Schemes",
            tools="LaTeX, MS Word Equation Editor, NCERT/CBSE Syllabus Alignment",
            desc="Structured unit tests, board-pattern question papers, competency MCQs, and clean step-by-step solutions.",
            role="Subject Matter Expert / Assessment Author",
            duration="Per-Paper / Retainer",
        ),
        PortfolioProject(
            index=3,
            title="LaTeX & TikZ Typesetting",
            category="Mathematical Equations, Scientific PDFs, Diagrams & Academic Formatting",
            tools="LaTeX (amsmath, tikz, pgfplots, beamer, biblatex), Overleaf",
            desc="Converting handwritten notes, scanned question papers, or Word drafts into crisp, print-ready LaTeX PDFs.",
            role="Remote LaTeX Typesetter",
            duration="Per-Project / Hourly",
        ),
        PortfolioProject(
            index=4,
            title="STEM Evaluation & AI Training",
            category="Math/Science Reasoning Verification, Rubric Grading & Formatting",
            tools="Step-by-step Verification, LaTeX Math Formatting",
            desc="Evaluating multi-step school/STEM solutions, spotting reasoning errors, and authoring clean verified answers.",
            role="STEM AI Trainer / Academic Reviewer",
            duration="Remote Flexible",
        ),
    ]

    return ApplicantProfile(
        name=name,
        email=email,
        portfolio_url=sample_url,
        headline=f"{qualification} · Online Tutor (Up to Class 10) · Question Papers & LaTeX",
        bio=(
            f"{qualification}. Teaching Class 1-10 across {subjects} ({boards}), "
            "designing original question papers with marking schemes, and typesetting technical/math documents in LaTeX."
        ),
        toolkit=skills,
        capabilities=f"{qualification} · {subjects} · LaTeX / TikZ / Overleaf",
        track="tutor",
        projects=projects,
    )


def match_tutor_lead_to_specialty(
    title: str,
    description: str,
    profile: ApplicantProfile,
) -> tuple[str, PortfolioProject]:
    """Classify a tutoring/academic/LaTeX role and select the closest capability focus."""
    haystack = f"{title} {description}".lower()
    by_title = {p.title: p for p in profile.projects}

    best_kind = "academic_general"
    best_title = "Class 1-10 Online Tutoring"
    best_score = 0

    for kind, terms, proj_title in TUTOR_SPECIALTY_RULES:
        score = sum(1 for term in terms if term in haystack)
        if score > best_score:
            best_score = score
            best_kind = kind
            best_title = proj_title

    chosen = by_title.get(best_title, profile.projects[0])
    return best_kind, chosen
