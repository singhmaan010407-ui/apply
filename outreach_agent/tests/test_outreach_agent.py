"""Automated unit and integration tests for outreach_agent."""

from __future__ import annotations

import csv
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from outreach_agent import cli
from outreach_agent.collectors import (
    collect_himalayas,
    collect_jobicy,
    collect_reddit_rss,
    collect_remotive,
    collect_serper_xray,
    collect_youtube_creators,
    import_csv_leads,
    import_text_leads,
)
from outreach_agent.dashboard import build_mailto_url, render_fast_apply_board
from outreach_agent.mailer import dispatch_email_batch
from outreach_agent.models import Lead
from outreach_agent.paid_filter import (
    classify_lead_pay,
    enrich_lead_classification,
    extract_public_emails,
    filter_leads,
    is_lead_relevant,
    is_location_eligible,
    is_tutor_academic_relevant,
    is_video_editing_relevant,
)
from outreach_agent.pitcher import clamp_linkedin_note, tailor_lead
from outreach_agent.portfolio_profile import (
    load_portfolio_profile,
    load_tutor_profile,
    match_lead_to_project,
    match_tutor_lead_to_specialty,
)
from outreach_agent.store import LeadStore


class FakeResponse:
    """Minimal mock HTTP response for collector tests."""

    def __init__(self, json_data=None, text: str = "", status_code: int = 200) -> None:
        self._json = json_data
        self.text = text
        self.status_code = status_code

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")

    def json(self):
        return self._json


def test_load_portfolio_profile_reads_live_index() -> None:
    profile = load_portfolio_profile()
    assert profile.name == "Akanksha Sinha"
    assert profile.email == "so.akanksha30@gmail.com"
    assert profile.portfolio_url == "https://gogutroon-droid.github.io/tanishq-cmd/"
    assert len(profile.projects) == 7
    titles = {p.title for p in profile.projects}
    assert "Talking Head Video Example" in titles
    assert "Metro Nocturne" in titles
    assert "Creative Collage" in titles


def test_match_lead_to_project_selects_relevant_reels() -> None:
    profile = load_portfolio_profile()
    kind_th, proj_th = match_lead_to_project(
        "YouTube Talking Head Video Editor Intern",
        "Need high retention founder podcast cuts and 3D growth diagrams.",
        profile,
    )
    assert kind_th == "talking_head"
    assert proj_th.title == "Talking Head Video Example"

    kind_mv, proj_mv = match_lead_to_project(
        "Indie Music Video Editor",
        "CRT analog aesthetic and lyric visuals for hip hop track.",
        profile,
    )
    assert kind_mv == "music_video"
    assert proj_mv.title == "Metro Nocturne"

    kind_3d, proj_3d = match_lead_to_project(
        "3D Compositor & Blender Motion Intern",
        "Blender 3D motion and audio interface art for luxury brand.",
        profile,
    )
    assert kind_3d == "motion_3d"
    assert proj_3d.title == "Crimson Resonance"


@pytest.mark.parametrize(
    ("title", "desc", "expected_status"),
    [
        ("Video Editing Intern", "Stipend: ₹2,000 - 10,000/month remote.", "CONFIRMED_PAID"),
        ("Reels Editor Intern", "Paid internship, INR 4500/month WFH.", "CONFIRMED_PAID"),
        ("Junior YouTube Editor", "Budget $35 per video, long-term retainer.", "CONFIRMED_PAID"),
        ("Video Editor", "No unpaid work! Paid Rs. 3,000 per month.", "CONFIRMED_PAID"),
        ("Video Editor Intern", "Unpaid internship for college credit and exposure.", "UNPAID_REJECTED"),
        ("Video Editing Intern", "No stipend provided, certificate only.", "UNPAID_REJECTED"),
        ("Shorts Editor", "Commission-only affiliate role, no budget.", "UNPAID_REJECTED"),
        ("Video Editor Intern", "Edit Premiere Pro & After Effects reels for our team.", "NEEDS_PAY_CHECK"),
        ("Video Editor", "Benefits include paid time off and flexible hours.", "NEEDS_PAY_CHECK"),
        ("Online Tutor", "Teaching learners since years 2018 online.", "NEEDS_PAY_CHECK"),
    ],
)
def test_paid_classifier_strict_rules(title: str, desc: str, expected_status: str) -> None:
    status, _, _ = classify_lead_pay(title, desc)
    assert status == expected_status


def test_location_eligibility_filter() -> None:
    assert is_location_eligible("India")
    assert is_location_eligible("Worldwide")
    assert is_location_eligible("Remote (India / APAC)")
    assert is_location_eligible("")
    assert not is_location_eligible("United States")
    assert not is_location_eligible("Philippines")
    assert not is_location_eligible("Brazil")


def test_stale_post_rejected() -> None:
    old_date = (datetime.now(timezone.utc) - timedelta(days=75)).isoformat()
    status, _, reason = classify_lead_pay(
        "Paid Video Editor Intern",
        "Stipend ₹8,000/month",
        published_at=old_date,
        max_age_days=45,
    )
    assert status == "STALE_REJECTED"
    assert "75 days old" in reason


def test_extract_public_emails_and_relevance() -> None:
    text = "Send reel to hiring@creativedesk.in or ignore team@example.com and frame@banner.png"
    assert extract_public_emails(text) == ["hiring@creativedesk.in"]
    assert is_video_editing_relevant("Video Editor Intern", "Premiere Pro and After Effects")
    assert not is_video_editing_relevant("Blog Copy Editor", "WordPress proofreading and grammar")


def test_collectors_parse_mocked_apis_and_rss() -> None:
    now_iso = datetime.now(timezone.utc).isoformat()
    session = MagicMock()

    def fake_get(url, **kwargs):
        if "remotive.com" in url:
            return FakeResponse(
                json_data={
                    "jobs": [
                        {
                            "title": "Junior Video Editor (Premiere Pro)",
                            "company_name": "GrowthCut Media",
                            "url": "https://remotive.com/remote-jobs/video-editor-1",
                            "salary": "$600/month",
                            "description": "<p>Edit YouTube talking head videos. Send reel to jobs@growthcut.io</p>",
                            "candidate_required_location": "Worldwide",
                            "publication_date": now_iso,
                        }
                    ]
                }
            )
        if "jobicy.com" in url:
            return FakeResponse(
                json_data={
                    "jobs": [
                        {
                            "jobTitle": "Video Editor Intern",
                            "companyName": "ClipLab",
                            "url": "https://jobicy.com/jobs/123",
                            "jobDescription": "Paid ₹8,000/month for Reels editing.",
                            "jobGeo": "India",
                            "pubDate": now_iso,
                            "salaryMin": 8000,
                            "salaryMax": 10000,
                            "salaryCurrency": "INR",
                        }
                    ]
                }
            )
        if "himalayas.app" in url:
            return FakeResponse(
                json_data={
                    "jobs": [
                        {
                            "title": "Motion & Video Editing Intern",
                            "companyName": "NovaStudio",
                            "applicationLink": "https://himalayas.app/jobs/novastudio/edit",
                            "description": "Paid internship with After Effects.",
                            "minSalary": 10000,
                            "maxSalary": 15000,
                            "currency": "INR",
                            "pubDate": datetime.now(timezone.utc).timestamp(),
                        }
                    ]
                }
            )
        if "reddit.com" in url:
            rss = f"""<?xml version="1.0" encoding="UTF-8"?>
            <feed xmlns="http://www.w3.org/2005/Atom">
              <entry>
                <title>[Hiring] Video Editor for YouTube Shorts ($25/video)</title>
                <link href="https://www.reddit.com/r/forhire/comments/abc123/"/>
                <updated>{now_iso}</updated>
                <author><name>/u/founder99</name></author>
                <content type="html">&lt;p&gt;Send portfolio to founder@shortsstudio.co&lt;/p&gt;</content>
              </entry>
              <entry>
                <title>[For Hire] I am a video editor looking for work</title>
                <link href="https://www.reddit.com/r/forhire/comments/skip/"/>
                <updated>{now_iso}</updated>
                <author><name>/u/rival</name></author>
                <content type="html">Skip me</content>
              </entry>
            </feed>"""
            return FakeResponse(text=rss)
        if "youtube/v3/search" in url:
            return FakeResponse(json_data={"items": [{"id": {"channelId": "UC123"}}]})
        if "youtube/v3/channels" in url:
            return FakeResponse(
                json_data={
                    "items": [
                        {
                            "id": "UC123",
                            "snippet": {
                                "title": "TechFounder India",
                                "description": "Business inquiries: collab@techfounder.in",
                            },
                            "statistics": {"subscriberCount": "85000", "hiddenSubscriberCount": False},
                        }
                    ]
                }
            )
        raise AssertionError(f"Unexpected URL: {url}")

    session.get.side_effect = fake_get
    session.post.return_value = FakeResponse(
        json_data={
            "organic": [
                {
                    "title": "Rohan Sharma on LinkedIn: Hiring Video Editor Intern (Stipend ₹6,000/mo)",
                    "link": "https://www.linkedin.com/posts/rohansharma_hiring-video-editor-123",
                    "snippet": "Looking for a video editor intern in Premiere Pro. Paid ₹6,000/month. Email rohan@d2cbrand.in",
                }
            ]
        }
    )

    rem_leads, _ = collect_remotive(session=session, queries=("video editor",))
    assert len(rem_leads) == 1
    assert rem_leads[0].contact_email == "jobs@growthcut.io"
    assert rem_leads[0].pay_status == "CONFIRMED_PAID"

    job_leads, _ = collect_jobicy(session=session, tags=("video",))
    assert len(job_leads) == 1
    assert job_leads[0].pay_status == "CONFIRMED_PAID"

    him_leads, _ = collect_himalayas(session=session, queries=("video editor",))
    assert len(him_leads) == 1
    assert him_leads[0].pay_status == "CONFIRMED_PAID"

    red_leads, _ = collect_reddit_rss(session=session, subreddits=("forhire",))
    assert len(red_leads) == 1
    assert red_leads[0].contact_email == "founder@shortsstudio.co"

    serp_leads, _ = collect_serper_xray("fake-key", session=session, queries=[{"name": "LI", "query": "test"}])
    assert len(serp_leads) == 1
    assert serp_leads[0].contact_email == "rohan@d2cbrand.in"

    yt_leads, _ = collect_youtube_creators("fake-yt", session=session, queries=("tech",))
    assert len(yt_leads) == 1
    assert yt_leads[0].contact_email == "collab@techfounder.in"
    assert yt_leads[0].pay_status == "CONFIRMED_PAID"


def test_store_dedupe_tailor_dashboard_and_safe_mailer(tmp_path: Path) -> None:
    profile = load_portfolio_profile()
    db_path = tmp_path / "leads.db"
    store = LeadStore(db_path)

    paid_lead = enrich_lead_classification(
        Lead(
            source="linkedin_post",
            title="Video Editing Intern (Reels & Shorts)",
            company_or_creator="Bloom Agency",
            url="https://www.linkedin.com/posts/bloom_1",
            description="Paid internship ₹5,000/month. Email talent@bloomagency.in with your reel.",
        )
    )
    dup_same_email = enrich_lead_classification(
        Lead(
            source="xray",
            title="Video Editing Intern (Reels & Shorts)",
            company_or_creator="Bloom Agency",
            url="https://www.linkedin.com/posts/bloom_duplicate",
            description="Paid internship ₹5,000/month. Email talent@bloomagency.in",
        )
    )
    unpaid_lead = enrich_lead_classification(
        Lead(
            source="csv",
            title="Unpaid Video Editor Intern",
            company_or_creator="FreeWork Co",
            url="https://example.org/unpaid",
            description="Unpaid internship, no stipend, free@freework.org",
        )
    )
    unknown_pay_lead = enrich_lead_classification(
        Lead(
            source="csv",
            title="Video Editor Intern",
            company_or_creator="Mystery Studio",
            url="https://example.org/mystery",
            description="Edit Premiere Pro videos. Email hello@mysterystudio.in",
        )
    )

    all_leads = [tailor_lead(x, profile) for x in (paid_lead, dup_same_email, unpaid_lead, unknown_pay_lead)]
    inserted, skipped = store.upsert_leads(all_leads)
    assert inserted == 3
    assert skipped == 1

    for lead in all_leads:
        assert len(lead.linkedin_note) <= 300
        assert profile.portfolio_url in lead.email_body

    kept_paid = filter_leads(all_leads, allow_needs_check=False)
    assert len(kept_paid) == 2  # paid_lead + dup_same_email prior to DB dedupe
    assert all(l.pay_status == "CONFIRMED_PAID" for l in kept_paid)

    # Mailer must strictly send/draft ONLY CONFIRMED_PAID leads, ignoring UNPAID_REJECTED & NEEDS_PAY_CHECK.
    stored = store.list_leads()
    dry_res = dispatch_email_batch(
        leads=stored,
        store=store,
        profile=profile,
        sender_email=profile.email,
        app_password="",
        mode="dry-run",
        limit=10,
    )
    assert dry_res.succeeded == 1
    assert dry_res.skipped_unpaid == 2

    # Mocked SMTP send records sent log and blocks duplicate send on second pass.
    with patch("outreach_agent.mailer.smtplib.SMTP_SSL") as mock_smtp:
        smtp_inst = mock_smtp.return_value.__enter__.return_value
        send_res = dispatch_email_batch(
            leads=stored,
            store=store,
            profile=profile,
            sender_email=profile.email,
            app_password="app-pw",
            mode="send",
            limit=10,
            delay_seconds=0,
        )
        assert send_res.succeeded == 1
        smtp_inst.send_message.assert_called_once()

        second_pass = dispatch_email_batch(
            leads=store.list_leads(),
            store=store,
            profile=profile,
            sender_email=profile.email,
            app_password="app-pw",
            mode="send",
            limit=10,
            delay_seconds=0,
        )
        assert second_pass.succeeded == 0
        assert second_pass.skipped_duplicate == 1

    # Render Fast-Apply Board HTML & export CSV.
    board_path = tmp_path / "fast_apply_board.html"
    render_fast_apply_board(store.list_leads(), profile, store.counts_summary(), board_path)
    html_out = board_path.read_text(encoding="utf-8")
    assert "Bloom Agency" in html_out
    assert "mailto:talent@bloomagency.in" in html_out
    assert build_mailto_url(paid_lead).startswith("mailto:talent@bloomagency.in?")

    csv_out = tmp_path / "paid.csv"
    count = store.export_csv(csv_out, pay_statuses=("CONFIRMED_PAID",))
    assert count == 1


def test_cli_import_csv_and_text_end_to_end(tmp_path: Path) -> None:
    csv_file = tmp_path / "internshala.csv"
    with csv_file.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["title", "company", "url", "stipend", "description"])
        writer.writeheader()
        writer.writerow(
            {
                "title": "Video Editing Intern",
                "company": "CreatorLabs",
                "url": "https://internshala.com/internship/detail/1",
                "stipend": "₹4,000 /month",
                "description": "Short-form reels editing in Premiere Pro.",
            }
        )
        writer.writerow(
            {
                "title": "Video Editor",
                "company": "NoPay",
                "url": "https://internshala.com/internship/detail/2",
                "stipend": "Unpaid",
                "description": "Unpaid internship for exposure.",
            }
        )

    txt_file = tmp_path / "posts.txt"
    txt_file.write_text(
        "Hiring Paid YouTube Video Editor Intern - ₹7,000/mo\n"
        "Send portfolio to editorjobs@studiox.in\n"
        "https://www.linkedin.com/posts/studiox_1\n",
        encoding="utf-8",
    )

    db_path = tmp_path / "cli.db"
    out_dir = tmp_path / "out"

    assert cli.main(["--db", str(db_path), "--output-dir", str(out_dir), "import-csv", str(csv_file)]) == 0
    assert cli.main(["--db", str(db_path), "--output-dir", str(out_dir), "import-text", str(txt_file)]) == 0
    assert cli.main(["--db", str(db_path), "--output-dir", str(out_dir), "dispatch", "--mode", "dry-run"]) == 0
    assert cli.main(["--db", str(db_path), "--output-dir", str(out_dir), "status"]) == 0

    assert (out_dir / "leads_paid.csv").exists()
    assert (out_dir / "fast_apply_board.html").exists()

    leads_imported = import_csv_leads(csv_file)
    assert [l.pay_status for l in leads_imported] == ["CONFIRMED_PAID", "UNPAID_REJECTED"]
    text_leads = import_text_leads(txt_file.read_text(encoding="utf-8"))
    assert len(text_leads) == 1
    assert text_leads[0].contact_email == "editorjobs@studiox.in"


def test_tutor_profile_scam_filter_matching_and_track_isolation(tmp_path: Path) -> None:
    tutor_profile = load_tutor_profile()
    assert tutor_profile.name == "Tarun"
    assert tutor_profile.email == "tarun2025@students.sau.ac.in"
    assert tutor_profile.track == "tutor"
    assert "Pursuing Bachelor's" in tutor_profile.headline

    # Anti-scam filter catches fee/deposit/captcha scams while keeping real paid tutor/LaTeX roles.
    assert classify_lead_pay("LaTeX Typing Work", "Pay Rs. 500 registration fee before starting.")[0] == "SCAM_REJECTED"
    assert classify_lead_pay("Online Tutor", "Refundable security deposit ₹1000 required.")[0] == "SCAM_REJECTED"
    assert classify_lead_pay("Home Work Typing", "Captcha typing daily payout ₹500")[0] == "SCAM_REJECTED"
    assert classify_lead_pay("Online Math Tutor Class 10", "Paid ₹400/hour remote CBSE tutor.")[0] == "CONFIRMED_PAID"

    # Relevance and specialty matching.
    assert is_tutor_academic_relevant("Remote LaTeX Typesetter", "Convert math papers to TikZ/Overleaf")
    assert is_tutor_academic_relevant("Class 10 Question Paper Setter", "CBSE Science MCQ and answer keys")
    assert not is_tutor_academic_relevant("Astrophysics PhD - AI Trainer", "LaTeX physics research")
    assert not is_tutor_academic_relevant("LaTex Specialist (Fluent in German) - AI Trainer", "LaTeX")
    assert not is_tutor_academic_relevant("Video Editor Intern", "Premiere Pro Reels editing")
    assert is_lead_relevant("LaTeX Typesetter", "Overleaf math document formatting", track="tutor")
    assert not is_lead_relevant("[FOR HIRE] Remote video editor", "Premiere Pro", track="video")
    assert not is_lead_relevant("How to Hire a Remote Video Editor", "Video editor guide", track="video")
    assert not is_lead_relevant("Online Science tutors", "Tutor directory", track="tutor", url="https://www.teacheron.com/tutors/x")

    k_latex, p_latex = match_tutor_lead_to_specialty(
        "Freelance LaTeX Typesetter",
        "Convert handwritten math notes into Overleaf PDF with TikZ diagrams.",
        tutor_profile,
    )
    assert k_latex == "latex_typesetting"
    assert p_latex.title == "LaTeX & TikZ Typesetting"

    k_qp, p_qp = match_tutor_lead_to_specialty(
        "Class 10 Subject Matter Expert",
        "Design CBSE Science question paper, mock test, and step-by-step marking scheme.",
        tutor_profile,
    )
    assert k_qp == "question_paper_sme"
    assert p_qp.title == "Question Papers & Solutions"

    # Track isolation in LeadStore + CLI + pitches (Tarun's email, never Akanksha's video portfolio).
    db_path = tmp_path / "shared.db"
    video_out = tmp_path / "out_video"
    tutor_out = tmp_path / "out_tutor"

    video_csv = tmp_path / "video.csv"
    with video_csv.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["title", "company", "url", "stipend", "email", "description"])
        w.writeheader()
        w.writerow(
            {
                "title": "Video Editor Intern",
                "company": "FilmCo",
                "url": "https://example.com/v1",
                "stipend": "₹5,000/mo",
                "email": "jobs@filmco.in",
                "description": "Premiere Pro reels",
            }
        )

    tutor_csv = tmp_path / "tutor.csv"
    with tutor_csv.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["title", "company", "url", "stipend", "email", "description"])
        w.writeheader()
        w.writerow(
            {
                "title": "Online Tutor Class 1-10 & LaTeX Question Paper Creator",
                "company": "EduSpark",
                "url": "https://example.com/t1",
                "stipend": "₹400/hr",
                "email": "academics@eduspark.in",
                "description": "Teach CBSE Class 10 Math/Science and prepare LaTeX question papers.",
            }
        )
        w.writerow(
            {
                "title": "Question Paper Typing Job",
                "company": "FakePortal",
                "url": "https://example.com/scam1",
                "stipend": "₹20,000/mo",
                "email": "scam@fakeportal.in",
                "description": "Pay registration fee of ₹499 to unlock typing projects.",
            }
        )

    assert cli.main(["--track", "video", "--db", str(db_path), "--output-dir", str(video_out), "import-csv", str(video_csv)]) == 0
    assert cli.main(["--track", "tutor", "--db", str(db_path), "--output-dir", str(tutor_out), "import-csv", str(tutor_csv)]) == 0
    assert cli.main(["--track", "tutor", "--db", str(db_path), "--output-dir", str(tutor_out), "dispatch", "--mode", "dry-run"]) == 0

    store = LeadStore(db_path)
    assert store.counts_summary(track="video")["confirmed_paid"] == 1
    assert store.counts_summary(track="tutor")["confirmed_paid"] == 1
    assert store.counts_summary(track="tutor")["rejected_unpaid_or_stale"] == 1

    tutor_leads = store.list_leads(track="tutor", pay_statuses=("CONFIRMED_PAID",))
    assert len(tutor_leads) == 1
    assert "tarun2025@students.sau.ac.in" in tutor_leads[0].email_body
    assert "so.akanksha30@gmail.com" not in tutor_leads[0].email_body
    assert "tanishq-cmd" not in tutor_leads[0].email_body
    assert len(tutor_leads[0].linkedin_note) <= 300

    board_html = (tutor_out / "fast_apply_board.html").read_text(encoding="utf-8")
    assert "Tarun" in board_html
    assert "Superprof India" in board_html
    assert "EduSpark" in board_html
    assert "FakePortal" not in board_html
