# Multi-Track Paid Outreach Agent

This workspace contains the live video-editing portfolio (`index.html`, published at `https://gogutroon-droid.github.io/tanishq-cmd/`) and a private, gitignored `outreach_agent/` pipeline supporting two isolated tracks:
1. `--track video` — **Akanksha Sinha** (`so.akanksha30@gmail.com`) video editing internships & remote creator/agency gigs
2. `--track tutor` — **Tarun** (`tarun2025@students.sau.ac.in`, Pursuing Bachelor's degree) online tutoring up to Class 10 (any subject), question paper / SME roles, STEM evaluation, and remote LaTeX typesetting

## Key Rules
- Do NOT commit or push `outreach_agent/`, `.claude/`, or `.env` to GitHub Pages.
- Enforce **paid-only** and **anti-scam** filtering (`CONFIRMED_PAID`): reject unpaid, exposure-only, stale, or registration-fee/deposit scams.
- Never automate LinkedIn scraping behind login walls, CAPTCHA bypassing, or portal form auto-submission.
- Never fabricate unverified degrees or credentials; edit `outreach_agent/tutor_profile.json` if adding a specific degree stream or LaTeX sample URL.

## Common Commands
- Video collect: `python -m outreach_agent.cli --track video collect`
- Tutor/LaTeX collect: `python -m outreach_agent.cli --track tutor collect`
- Import CSV / pasted posts: `python -m outreach_agent.cli --track tutor import-csv path/to/file.csv`
- Preview safe email batch: `python -m outreach_agent.cli --track tutor dispatch --mode dry-run --limit 25`
- Create Gmail Drafts: `python -m outreach_agent.cli --track tutor dispatch --mode drafts --limit 25`
- Check pipeline stats: `python -m outreach_agent.cli --track tutor status`
- Run tests: `pytest outreach_agent/tests`
