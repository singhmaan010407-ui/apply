"""Unified CLI for automated paid video editing lead collection, tailoring, and safe outreach."""

from __future__ import annotations

import argparse
import os
from pathlib import Path
from typing import Any

from .collectors import import_csv_leads, import_text_leads, run_all_collectors
from .dashboard import render_fast_apply_board
from .mailer import dispatch_email_batch
from .models import ApplicantProfile
from .paid_filter import is_lead_relevant, is_location_eligible
from .pitcher import tailor_lead
from .portfolio_profile import load_portfolio_profile, load_tutor_profile
from .store import LeadStore

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_DB_PATH = BASE_DIR / "data" / "leads.db"
DEFAULT_OUTPUT_DIR = BASE_DIR / "output"
DEFAULT_ENV_PATH = BASE_DIR / ".env"


def load_dotenv_file(env_path: Path = DEFAULT_ENV_PATH) -> dict[str, str]:
    """Load simple KEY=VALUE lines from .env without requiring external dependencies."""
    loaded: dict[str, str] = {}
    if not env_path.exists():
        return loaded
    for line in env_path.read_text(encoding="utf-8").splitlines():
        clean = line.strip()
        if not clean or clean.startswith("#") or "=" not in clean:
            continue
        key, val = clean.split("=", 1)
        k = key.strip()
        v = val.strip().strip('"').strip("'")
        loaded[k] = v
        os.environ.setdefault(k, v)
    return loaded


def get_runtime_config() -> dict[str, Any]:
    """Assemble runtime configuration from environment variables and .env."""
    load_dotenv_file()
    return {
        "serper_api_key": os.environ.get("SERPER_API_KEY", ""),
        "google_cse_api_key": os.environ.get("GOOGLE_CSE_API_KEY", ""),
        "google_cse_cx": os.environ.get("GOOGLE_CSE_CX", ""),
        "youtube_api_key": os.environ.get("YOUTUBE_API_KEY", ""),
        "himalayas_api_key": os.environ.get("HIMALAYAS_API_KEY", ""),
        "anthropic_api_key": os.environ.get("ANTHROPIC_API_KEY", ""),
        "reddit_username": os.environ.get("REDDIT_USERNAME", "local_applicant"),
        "gmail_address": os.environ.get("GMAIL_ADDRESS", ""),
        "gmail_app_password": os.environ.get("GMAIL_APP_PASSWORD", ""),
        "tutor_gmail_address": os.environ.get("TUTOR_GMAIL_ADDRESS", ""),
        "tutor_gmail_app_password": os.environ.get("TUTOR_GMAIL_APP_PASSWORD", ""),
        "max_age_days": int(os.environ.get("MAX_AGE_DAYS", "45")),
    }


def resolve_profile(track: str) -> ApplicantProfile:
    """Load the applicant profile corresponding to the active track."""
    return load_tutor_profile() if track == "tutor" else load_portfolio_profile()


def resolve_output_dir(args: argparse.Namespace) -> Path:
    """Resolve track-separated default output directory unless explicitly overridden."""
    if args.output_dir:
        return Path(args.output_dir)
    return DEFAULT_OUTPUT_DIR / "tutor" if args.track == "tutor" else DEFAULT_OUTPUT_DIR


def refresh_outputs(
    store: LeadStore,
    track: str = "video",
    output_dir: Path = DEFAULT_OUTPUT_DIR,
) -> dict[str, int]:
    """Regenerate paid CSV exports and the local HTML Fast-Apply Board for a track."""
    profile = resolve_profile(track)
    summary = store.counts_summary(track=track)

    store.export_csv(output_dir / "leads_paid.csv", pay_statuses=("CONFIRMED_PAID",), track=track)
    store.export_csv(output_dir / "leads_verify_pay.csv", pay_statuses=("NEEDS_PAY_CHECK",), track=track)

    board_leads = store.list_leads(
        pay_statuses=("CONFIRMED_PAID", "NEEDS_PAY_CHECK"),
        track=track,
        limit=2000,
    )
    render_fast_apply_board(board_leads, profile, summary, output_dir / "fast_apply_board.html")
    return summary


def cmd_collect(args: argparse.Namespace) -> int:
    cfg = get_runtime_config()
    track = args.track
    profile = resolve_profile(track)
    out_dir = resolve_output_dir(args)
    store = LeadStore(Path(args.db))

    report = run_all_collectors(cfg, track=track)
    relevant_leads = [
        lead
        for lead in report.leads
        if lead.source == "youtube_api_creator"
        or (is_lead_relevant(lead.title, lead.description, track=track, url=lead.url) and is_location_eligible(lead.location))
    ]
    tailored = [
        tailor_lead(
            lead,
            profile,
            anthropic_api_key=cfg["anthropic_api_key"] if args.ai_tailor else "",
            use_claude_cli=args.claude_cli,
        )
        for lead in relevant_leads
    ]
    inserted, skipped = store.upsert_leads(tailored)
    summary = refresh_outputs(store, track=track, output_dir=out_dir)

    print(f"Track: {track} | Source breakdown:", report.source_counts)
    for w in report.warnings:
        print("Notice:", w)
    print(f"Upserted {inserted} new leads ({skipped} duplicates skipped).")
    print("Pipeline summary:", summary)
    print("Fast-Apply Board:", out_dir / "fast_apply_board.html")
    return 0


def cmd_import_csv(args: argparse.Namespace) -> int:
    cfg = get_runtime_config()
    track = args.track
    profile = resolve_profile(track)
    out_dir = resolve_output_dir(args)
    store = LeadStore(Path(args.db))

    leads = import_csv_leads(Path(args.path), track=track, max_age_days=cfg["max_age_days"])
    tailored = [tailor_lead(lead, profile) for lead in leads]
    inserted, skipped = store.upsert_leads(tailored)
    summary = refresh_outputs(store, track=track, output_dir=out_dir)
    print(f"Imported CSV ({track}): {inserted} new, {skipped} duplicates skipped. Summary: {summary}")
    return 0


def cmd_import_text(args: argparse.Namespace) -> int:
    cfg = get_runtime_config()
    track = args.track
    profile = resolve_profile(track)
    out_dir = resolve_output_dir(args)
    store = LeadStore(Path(args.db))

    raw = Path(args.path).read_text(encoding="utf-8")
    leads = import_text_leads(raw, track=track, max_age_days=cfg["max_age_days"])
    tailored = [tailor_lead(lead, profile) for lead in leads]
    inserted, skipped = store.upsert_leads(tailored)
    summary = refresh_outputs(store, track=track, output_dir=out_dir)
    print(f"Imported text notes ({track}): {inserted} new, {skipped} duplicates skipped. Summary: {summary}")
    return 0


def cmd_tailor(args: argparse.Namespace) -> int:
    cfg = get_runtime_config()
    track = args.track
    profile = resolve_profile(track)
    out_dir = resolve_output_dir(args)
    store = LeadStore(Path(args.db))

    leads = store.list_leads(pay_statuses=("CONFIRMED_PAID", "NEEDS_PAY_CHECK"), track=track, limit=args.limit)
    updated = [
        tailor_lead(
            lead,
            profile,
            anthropic_api_key=cfg["anthropic_api_key"] if args.ai_tailor else "",
            use_claude_cli=args.claude_cli,
        )
        for lead in leads
    ]
    store.update_pitches(updated)
    refresh_outputs(store, track=track, output_dir=out_dir)
    print(f"Tailored pitches ({track}) for {len(updated)} leads.")
    return 0


def cmd_dispatch(args: argparse.Namespace) -> int:
    cfg = get_runtime_config()
    track = args.track
    profile = resolve_profile(track)
    out_dir = resolve_output_dir(args)
    store = LeadStore(Path(args.db))

    mode = args.mode
    if mode == "send" and not args.confirm_send:
        print("Refusing live send without --confirm-send. Re-run with --mode drafts or add --confirm-send.")
        return 2

    sender_email = (cfg["tutor_gmail_address"] if track == "tutor" else "") or cfg["gmail_address"] or profile.email
    app_pw = (cfg["tutor_gmail_app_password"] if track == "tutor" else "") or cfg["gmail_app_password"]

    leads = store.list_leads(pay_statuses=("CONFIRMED_PAID",), channel="email", track=track, limit=500)
    res = dispatch_email_batch(
        leads=leads,
        store=store,
        profile=profile,
        sender_email=sender_email,
        app_password=app_pw,
        mode=mode,
        limit=args.limit,
        delay_seconds=args.delay,
    )
    refresh_outputs(store, track=track, output_dir=out_dir)
    print(
        f"Track={track} | Mode={mode} | processed={res.processed}, succeeded={res.succeeded}, "
        f"skipped_unpaid={res.skipped_unpaid}, skipped_dup={res.skipped_duplicate}"
    )
    for err in res.errors:
        print("Error:", err)
    return 0 if not res.errors else 1


def cmd_status(args: argparse.Namespace) -> int:
    track = args.track
    out_dir = resolve_output_dir(args)
    store = LeadStore(Path(args.db))
    summary = refresh_outputs(store, track=track, output_dir=out_dir)
    print(f"Pipeline status ({track}):", summary)
    print(f"Progress toward 500 paid target ({track}): {summary['confirmed_paid']} / 500")
    print("Fast-Apply Board:", out_dir / "fast_apply_board.html")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Paid Video Editing & Online Tutor/LaTeX Outreach CLI")
    parser.add_argument("--track", choices=("video", "tutor"), default="video", help="Outreach track")
    parser.add_argument("--db", default=str(DEFAULT_DB_PATH), help="SQLite database path")
    parser.add_argument("--output-dir", default="", help="Output directory override")
    sub = parser.add_subparsers(dest="command", required=True)

    p_collect = sub.add_parser("collect", help="Collect paid leads from configured public APIs/feeds")
    p_collect.add_argument("--ai-tailor", action="store_true", help="Use ANTHROPIC_API_KEY to polish pitches")
    p_collect.add_argument("--claude-cli", action="store_true", help="Use local `claude -p` CLI for pitches")
    p_collect.set_defaults(func=cmd_collect)

    p_csv = sub.add_parser("import-csv", help="Import leads from a CSV file")
    p_csv.add_argument("path", help="Path to CSV file")
    p_csv.set_defaults(func=cmd_import_csv)

    p_txt = sub.add_parser("import-text", help="Import pasted job/post text blocks")
    p_txt.add_argument("path", help="Path to text file")
    p_txt.set_defaults(func=cmd_import_text)

    p_tailor = sub.add_parser("tailor", help="Regenerate tailored pitches for stored leads")
    p_tailor.add_argument("--limit", type=int, default=200)
    p_tailor.add_argument("--ai-tailor", action="store_true")
    p_tailor.add_argument("--claude-cli", action="store_true")
    p_tailor.set_defaults(func=cmd_tailor)

    p_disp = sub.add_parser("dispatch", help="Preview, create Gmail drafts, or send approved paid emails")
    p_disp.add_argument("--mode", choices=("dry-run", "drafts", "send"), default="dry-run")
    p_disp.add_argument("--limit", type=int, default=25)
    p_disp.add_argument("--delay", type=float, default=15.0)
    p_disp.add_argument("--confirm-send", action="store_true")
    p_disp.set_defaults(func=cmd_dispatch)

    p_stat = sub.add_parser("status", help="Show lead counts and regenerate Fast-Apply Board")
    p_stat.set_defaults(func=cmd_status)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
