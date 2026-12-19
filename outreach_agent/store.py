"""SQLite persistence and CSV export with multi-key deduplication."""

from __future__ import annotations

import csv
import json
from pathlib import Path
import sqlite3
from typing import Iterable

from .models import Lead, utc_now_iso

CSV_FIELDS: tuple[str, ...] = (
    "lead_id",
    "track",
    "status",
    "pay_status",
    "pay_text",
    "apply_channel",
    "source",
    "title",
    "company_or_creator",
    "contact_email",
    "url",
    "location",
    "role_kind",
    "matched_project",
    "published_at",
    "collected_at",
    "email_subject",
    "email_body",
    "linkedin_note",
    "short_pitch",
    "pay_reason",
)


class LeadStore:
    """Persistent lead store backed by SQLite with duplicate-safe upserts."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS leads (
                    lead_id TEXT PRIMARY KEY,
                    source TEXT NOT NULL,
                    title TEXT NOT NULL,
                    company_or_creator TEXT NOT NULL,
                    url TEXT NOT NULL,
                    description TEXT NOT NULL,
                    location TEXT NOT NULL,
                    contact_email TEXT NOT NULL,
                    published_at TEXT NOT NULL,
                    pay_text TEXT NOT NULL,
                    pay_status TEXT NOT NULL,
                    pay_reason TEXT NOT NULL,
                    role_kind TEXT NOT NULL,
                    matched_project TEXT NOT NULL,
                    apply_channel TEXT NOT NULL,
                    status TEXT NOT NULL,
                    email_subject TEXT NOT NULL,
                    email_body TEXT NOT NULL,
                    linkedin_note TEXT NOT NULL,
                    short_pitch TEXT NOT NULL,
                    track TEXT NOT NULL DEFAULT 'video',
                    collected_at TEXT NOT NULL,
                    raw_meta TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS dedupe_keys (
                    alias TEXT PRIMARY KEY,
                    lead_id TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS send_log (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    lead_id TEXT NOT NULL,
                    recipient TEXT NOT NULL,
                    channel TEXT NOT NULL,
                    mode TEXT NOT NULL,
                    track TEXT NOT NULL DEFAULT 'video',
                    sent_at TEXT NOT NULL
                );
                """
            )
            lead_cols = {r["name"] for r in conn.execute("PRAGMA table_info(leads)").fetchall()}
            if "track" not in lead_cols:
                conn.execute("ALTER TABLE leads ADD COLUMN track TEXT NOT NULL DEFAULT 'video'")
            send_cols = {r["name"] for r in conn.execute("PRAGMA table_info(send_log)").fetchall()}
            if "track" not in send_cols:
                conn.execute("ALTER TABLE send_log ADD COLUMN track TEXT NOT NULL DEFAULT 'video'")

    def upsert_leads(self, leads: Iterable[Lead]) -> tuple[int, int]:
        """Insert new unique leads; skip duplicates by URL, email, or org+title.

        Returns (inserted_count, skipped_duplicate_count).
        """
        inserted = 0
        skipped = 0
        with self._connect() as conn:
            for lead in leads:
                aliases = lead.dedupe_aliases()
                placeholders = ",".join("?" for _ in aliases)
                existing = conn.execute(
                    f"SELECT lead_id FROM dedupe_keys WHERE alias IN ({placeholders}) LIMIT 1",
                    aliases,
                ).fetchone()
                if existing:
                    skipped += 1
                    continue

                conn.execute(
                    """
                    INSERT INTO leads (
                        lead_id, source, title, company_or_creator, url, description,
                        location, contact_email, published_at, pay_text, pay_status,
                        pay_reason, role_kind, matched_project, apply_channel, status,
                        email_subject, email_body, linkedin_note, short_pitch, track,
                        collected_at, raw_meta
                    ) VALUES (
                        ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?
                    )
                    """,
                    (
                        lead.lead_id,
                        lead.source,
                        lead.title,
                        lead.company_or_creator,
                        lead.url,
                        lead.description,
                        lead.location,
                        lead.contact_email,
                        lead.published_at,
                        lead.pay_text,
                        lead.pay_status,
                        lead.pay_reason,
                        lead.role_kind,
                        lead.matched_project,
                        lead.apply_channel,
                        lead.status,
                        lead.email_subject,
                        lead.email_body,
                        lead.linkedin_note,
                        lead.short_pitch,
                        lead.track,
                        lead.collected_at,
                        json.dumps(lead.raw_meta, ensure_ascii=False),
                    ),
                )
                for alias in aliases:
                    conn.execute(
                        "INSERT OR IGNORE INTO dedupe_keys (alias, lead_id) VALUES (?, ?)",
                        (alias, lead.lead_id),
                    )
                inserted += 1
        return inserted, skipped

    def list_leads(
        self,
        pay_statuses: tuple[str, ...] | None = None,
        statuses: tuple[str, ...] | None = None,
        channel: str | None = None,
        track: str | None = None,
        limit: int = 1000,
    ) -> list[Lead]:
        """Query stored leads with optional filters."""
        clauses: list[str] = []
        params: list[object] = []
        if track:
            clauses.append("track = ?")
            params.append(track)
        if pay_statuses:
            clauses.append(f"pay_status IN ({','.join('?' for _ in pay_statuses)})")
            params.extend(pay_statuses)
        if statuses:
            clauses.append(f"status IN ({','.join('?' for _ in statuses)})")
            params.extend(statuses)
        if channel:
            clauses.append("apply_channel = ?")
            params.append(channel)

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        sql = f"SELECT * FROM leads {where_sql} ORDER BY collected_at DESC LIMIT ?"
        params.append(limit)

        with self._connect() as conn:
            rows = conn.execute(sql, params).fetchall()

        results: list[Lead] = []
        for row in rows:
            results.append(
                Lead(
                    lead_id=row["lead_id"],
                    source=row["source"],
                    title=row["title"],
                    company_or_creator=row["company_or_creator"],
                    url=row["url"],
                    description=row["description"],
                    location=row["location"],
                    contact_email=row["contact_email"],
                    published_at=row["published_at"],
                    pay_text=row["pay_text"],
                    pay_status=row["pay_status"],
                    pay_reason=row["pay_reason"],
                    role_kind=row["role_kind"],
                    matched_project=row["matched_project"],
                    apply_channel=row["apply_channel"],
                    status=row["status"],
                    email_subject=row["email_subject"],
                    email_body=row["email_body"],
                    linkedin_note=row["linkedin_note"],
                    short_pitch=row["short_pitch"],
                    track=row["track"],
                    collected_at=row["collected_at"],
                    raw_meta=json.loads(row["raw_meta"] or "{}"),
                )
            )
        return results

    def update_pitches(self, leads: Iterable[Lead]) -> None:
        """Persist updated pitch fields and project matching."""
        with self._connect() as conn:
            for lead in leads:
                conn.execute(
                    """
                    UPDATE leads
                    SET role_kind = ?, matched_project = ?, email_subject = ?,
                        email_body = ?, linkedin_note = ?, short_pitch = ?
                    WHERE lead_id = ?
                    """,
                    (
                        lead.role_kind,
                        lead.matched_project,
                        lead.email_subject,
                        lead.email_body,
                        lead.linkedin_note,
                        lead.short_pitch,
                        lead.lead_id,
                    ),
                )

    def mark_status(self, lead_id: str, status: str) -> None:
        """Update workflow status for a lead."""
        with self._connect() as conn:
            conn.execute("UPDATE leads SET status = ? WHERE lead_id = ?", (status, lead_id))

    def has_contacted_recipient(self, recipient: str, track: str = "video") -> bool:
        """Check whether an email address has already been contacted on this track."""
        clean = recipient.strip().lower()
        if not clean:
            return False
        with self._connect() as conn:
            row = conn.execute(
                "SELECT 1 FROM send_log WHERE lower(recipient) = ? AND track = ? AND mode = 'sent' LIMIT 1",
                (clean, track),
            ).fetchone()
        return row is not None

    def record_send(self, lead_id: str, recipient: str, channel: str, mode: str, track: str = "video") -> None:
        """Log an email draft or send event."""
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO send_log (lead_id, recipient, channel, mode, track, sent_at) VALUES (?, ?, ?, ?, ?, ?)",
                (lead_id, recipient.strip().lower(), channel, mode, track, utc_now_iso()),
            )
            new_status = "applied" if mode == "sent" else "drafted"
            conn.execute("UPDATE leads SET status = ? WHERE lead_id = ?", (new_status, lead_id))

    def counts_summary(self, track: str | None = None) -> dict[str, int]:
        """Return counts grouped by pay_status and application status."""
        where_track = "WHERE track = ?" if track else ""
        and_track = "AND track = ?" if track else ""
        args: tuple[object, ...] = (track,) if track else ()
        with self._connect() as conn:
            total = conn.execute(f"SELECT COUNT(*) FROM leads {where_track}", args).fetchone()[0]
            paid = conn.execute(
                f"SELECT COUNT(*) FROM leads WHERE pay_status = 'CONFIRMED_PAID' {and_track}", args
            ).fetchone()[0]
            check = conn.execute(
                f"SELECT COUNT(*) FROM leads WHERE pay_status = 'NEEDS_PAY_CHECK' {and_track}", args
            ).fetchone()[0]
            rejected = conn.execute(
                f"SELECT COUNT(*) FROM leads WHERE pay_status IN ('UNPAID_REJECTED', 'STALE_REJECTED', 'SCAM_REJECTED') {and_track}",
                args,
            ).fetchone()[0]
            with_email = conn.execute(
                f"SELECT COUNT(*) FROM leads WHERE pay_status = 'CONFIRMED_PAID' AND contact_email != '' {and_track}",
                args,
            ).fetchone()[0]
            applied = conn.execute(
                f"SELECT COUNT(*) FROM leads WHERE status = 'applied' {and_track}", args
            ).fetchone()[0]
        return {
            "total": total,
            "confirmed_paid": paid,
            "needs_pay_check": check,
            "rejected_unpaid_or_stale": rejected,
            "confirmed_paid_with_email": with_email,
            "applied": applied,
        }

    def export_csv(
        self,
        output_path: Path,
        pay_statuses: tuple[str, ...] = ("CONFIRMED_PAID",),
        track: str | None = None,
    ) -> int:
        """Export filtered leads to CSV for spreadsheet tracking."""
        rows = self.list_leads(pay_statuses=pay_statuses, track=track, limit=5000)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with output_path.open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(CSV_FIELDS))
            writer.writeheader()
            for lead in rows:
                data = lead.to_dict()
                writer.writerow({k: data.get(k, "") for k in CSV_FIELDS})
        return len(rows)
