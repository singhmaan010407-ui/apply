# Team Fast-Apply Hub (`apply`)

Centralized sourcing, paid-only filtering, pitch generation, and fast-apply boards for the team across two tracks:
1. **Video Editing Track (`--track video`)** — 113 confirmed-paid + 127 verify-pay leads (`outreach_agent/output/fast_apply_board.html`)
2. **Online Tutor / Question Paper / SME / LaTeX Track (`--track tutor`)** — 49 confirmed-paid + 124 verify-pay leads (`outreach_agent/output/tutor/fast_apply_board.html`)
3. **Sanitized Team CV (`cv/CV_Redacted.pdf`)** — Photo and personal details removed; contact email set to `singh.maan010407@gmail.com`.

## Team Quickstart (No Setup Needed to Apply)
- Open `index.html` (or enable GitHub Pages on `main` root) to access both Fast-Apply Boards and download `cv/CV_Redacted.pdf`.
- On each board card: click **Copy Pitch** (or **Copy LinkedIn Note**) -> **Open Posting** -> apply -> **Mark Applied** (saved in browser `localStorage`).

## Running Automated Lead Collection Locally
```bash
pip install -r requirements.txt
cp outreach_agent/.env.example outreach_agent/.env
# Add your own SERPER_API_KEY (and optional YOUTUBE_API_KEY / GMAIL_* App Password) in outreach_agent/.env

python -m outreach_agent.cli --track tutor collect
python -m outreach_agent.cli --track video collect
```

## Importing CSVs & Creating Safe Gmail Drafts
```bash
python -m outreach_agent.cli --track tutor import-csv exported.csv
python -m outreach_agent.cli --track tutor dispatch --mode dry-run --limit 25
python -m outreach_agent.cli --track tutor dispatch --mode drafts --limit 25
```

## Security & Platform Safety
- Never commit `.env` or API keys to this repository.
- Paid-only & anti-scam filters strictly block unpaid, exposure-only, and fee/deposit scams.
- Never run automated scraping or mass-submission bots behind LinkedIn/Internshala/TeacherOn login or CAPTCHA gates.
