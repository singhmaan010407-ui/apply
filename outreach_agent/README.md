# Paid Outreach System (Video Editing + Online Tutor / Question Paper / LaTeX)

Private, gitignored sourcing + tailoring + safe-outreach automation supporting two completely isolated tracks:
- **`--track video`** (default): **Akanksha Sinha** (`so.akanksha30@gmail.com`) — video editing internships & remote creator/agency work via `https://gogutroon-droid.github.io/tanishq-cmd/`.
- **`--track tutor`**: **Tarun** (`tarun2025@students.sau.ac.in`, Pursuing Bachelor's degree) — online tutoring up to Class 10 (any subject), question paper setting & answer keys, Subject Matter Expert (SME) / STEM AI evaluation, and remote LaTeX/TikZ typesetting.

## Safety & Anti-Scam Protections
- **Paid-Only & Scam Filter:** Rejects unpaid, exposure-only, stale (>45d), and fake "registration fee / security deposit / captcha typing" scams (`SCAM_REJECTED`).
- **No Auto-Bots:** Never scrapes LinkedIn behind login walls, bypasses CAPTCHAs, or auto-submits forms on LinkedIn, Internshala, Superprof, TeacherOn, Vedantu, or Chegg.

## Quickstart (Tutor / Question Paper / LaTeX Track)
1. Optional: update `outreach_agent/tutor_profile.json` if you want to add your exact degree stream or a Google Drive / GitHub link with sample compiled LaTeX question papers or a demo clip.
2. Run collection from public sources (and Serper/Google CSE if configured in `outreach_agent/.env`):
   ```powershell
   python -m outreach_agent.cli --track tutor collect
   ```
3. Open `outreach_agent/output/tutor/fast_apply_board.html` in your browser for:
   - Past-week Google X-Ray searches (LinkedIn Tutors/SMEs/LaTeX posts, Internshala Paid SME/Teaching, Unstop, Indeed/Publishers, Outlier/Alignerr)
   - Direct paid portals (Superprof, TeacherOn, Internshala SME, Chegg, Vedantu, Indeed, LinkedIn Jobs, Outlier)
   - 1-click `mailto:`, LinkedIn notes (≤300 chars), and TeacherOn/Internshala cover pitches
4. Import exported CSVs or pasted job posts:
   ```powershell
   python -m outreach_agent.cli --track tutor import-csv path\to\exported.csv
   python -m outreach_agent.cli --track tutor import-text path\to\pasted_posts.txt
   ```
5. Preview or create Gmail Drafts safely (`TUTOR_GMAIL_ADDRESS` / `TUTOR_GMAIL_APP_PASSWORD` in `outreach_agent/.env`):
   ```powershell
   python -m outreach_agent.cli --track tutor dispatch --mode dry-run --limit 25
   python -m outreach_agent.cli --track tutor dispatch --mode drafts --limit 25
   ```

## Using Inside Claude Code
Launch `claude` in `c:\Users\Krait\Desktop\goldenweb`:
- `/find-tutor-latex-roles` — collect paid tutoring, SME, question-paper, and LaTeX leads
- `/find-paid-roles` — collect paid video editing leads
- `/fast-apply-batch` — prepare or send approved email batches
- Subagents: `tutor-latex-scout` and `paid-editor-scout`
