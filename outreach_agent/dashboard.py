"""Generate a local static HTML Fast-Apply Command Board for rapid human-in-the-loop outreach."""

from __future__ import annotations

import html
import json
from pathlib import Path
from urllib.parse import quote

from .collectors import build_xray_links, get_portal_links
from .models import ApplicantProfile, Lead


def build_mailto_url(lead: Lead) -> str:
    """Construct a safe RFC-compliant mailto URI for 1-click email opening."""
    if not lead.contact_email:
        return ""
    subj = quote(lead.email_subject)
    body = quote(lead.email_body)
    return f"mailto:{lead.contact_email}?subject={subj}&body={body}"


def render_fast_apply_board(
    leads: list[Lead],
    profile: ApplicantProfile,
    summary: dict[str, int],
    output_path: Path,
) -> Path:
    """Write a self-contained interactive HTML board with copy/mailto buttons and X-Ray links."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    track = profile.track or "video"
    xray_links = build_xray_links(track)
    portal_links = get_portal_links(track)

    board_title = (
        "Paid Online Tutor, Question Paper & LaTeX Fast-Apply Board"
        if track == "tutor"
        else "Paid Video Editing Fast-Apply Board"
    )
    xray_heading = (
        "1. Live Google X-Ray Links (LinkedIn Tutors, SMEs, Question Papers, LaTeX, Outlier/Alignerr)"
        if track == "tutor"
        else "1. Live Google X-Ray Links (LinkedIn Hiring Posts, Internshala, Unstop, YTJobs, X)"
    )
    portfolio_link_html = (
        f' · <a href="{html.escape(profile.portfolio_url)}" target="_blank" style="color:#fbbf24">{html.escape(profile.portfolio_url)}</a>'
        if profile.portfolio_url
        else f" · {html.escape(profile.headline)}"
    )
    storage_key = f"tanishq_{track}_paid_applied_ids_v1"

    serialized_leads = []
    for lead in leads:
        serialized_leads.append(
            {
                "id": lead.lead_id,
                "source": lead.source,
                "title": lead.title,
                "company": lead.company_or_creator,
                "url": lead.url,
                "location": lead.location,
                "email": lead.contact_email,
                "payStatus": lead.pay_status,
                "payText": lead.pay_text or "Check pay",
                "matchedProject": lead.matched_project,
                "status": lead.status,
                "emailSubject": lead.email_subject,
                "emailBody": lead.email_body,
                "linkedinNote": lead.linkedin_note,
                "shortPitch": lead.short_pitch,
                "mailto": build_mailto_url(lead),
                "description": lead.description[:280],
            }
        )

    xray_html = "\n".join(
        f'<a class="chip-link" href="{html.escape(x["google_url"])}" target="_blank" rel="noopener">'
        f'{html.escape(x["name"])}</a>'
        for x in xray_links
    )
    portal_html = "\n".join(
        f'<div class="portal-item"><a href="{html.escape(p["url"])}" target="_blank" rel="noopener">'
        f'{html.escape(p["platform"])}</a><span>{html.escape(p["tip"])}</span></div>'
        for p in portal_links
    )

    leads_json = json.dumps(serialized_leads, ensure_ascii=False).replace("</", "<\\/")

    html_doc = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(board_title)} — {html.escape(profile.name)}</title>
<style>
  :root {{
    --bg: #0f1115;
    --panel: #171a21;
    --card: #1d212b;
    --border: #2b3140;
    --text: #f3f5f8;
    --muted: #9aa3b2;
    --accent: #f59e0b;
    --green: #10b981;
    --blue: #3b82f6;
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    background: var(--bg);
    color: var(--text);
    line-height: 1.45;
  }}
  header {{
    padding: 20px 24px;
    border-bottom: 1px solid var(--border);
    background: var(--panel);
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    gap: 16px;
    align-items: center;
  }}
  h1 {{ margin: 0 0 4px; font-size: 20px; }}
  .sub {{ color: var(--muted); font-size: 13px; }}
  .stats {{ display: flex; gap: 12px; flex-wrap: wrap; }}
  .stat {{
    background: var(--card);
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 8px 14px;
    min-width: 110px;
  }}
  .stat strong {{ display: block; font-size: 18px; color: var(--accent); }}
  .stat span {{ font-size: 11px; color: var(--muted); text-transform: uppercase; }}
  main {{ max-width: 1280px; margin: 0 auto; padding: 20px 24px 60px; }}
  section {{
    background: var(--panel);
    border: 1px solid var(--border);
    border-radius: 12px;
    padding: 16px;
    margin-bottom: 18px;
  }}
  h2 {{ margin: 0 0 10px; font-size: 15px; }}
  .chips {{ display: flex; flex-wrap: wrap; gap: 8px; }}
  .chip-link {{
    color: var(--text);
    background: var(--card);
    border: 1px solid var(--border);
    padding: 7px 11px;
    border-radius: 8px;
    font-size: 12px;
    text-decoration: none;
  }}
  .chip-link:hover {{ border-color: var(--accent); color: var(--accent); }}
  .portals {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); gap: 10px; }}
  .portal-item {{
    background: var(--card);
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 10px 12px;
    font-size: 12px;
  }}
  .portal-item a {{ display: block; color: var(--blue); font-weight: 600; text-decoration: none; margin-bottom: 4px; }}
  .portal-item span {{ color: var(--muted); }}
  .controls {{
    display: flex;
    flex-wrap: wrap;
    gap: 10px;
    margin-bottom: 14px;
  }}
  input, select {{
    background: var(--card);
    color: var(--text);
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 8px 12px;
    font-size: 13px;
  }}
  input {{ flex: 1 1 240px; }}
  .lead-list {{ display: grid; gap: 12px; }}
  .lead-card {{
    background: var(--card);
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 14px;
  }}
  .lead-card.done {{ opacity: 0.55; border-color: var(--green); }}
  .lead-top {{
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    gap: 10px;
    margin-bottom: 8px;
  }}
  .lead-title {{ font-weight: 700; font-size: 15px; }}
  .badges {{ display: flex; gap: 6px; flex-wrap: wrap; align-items: center; }}
  .badge {{
    font-size: 11px;
    padding: 3px 8px;
    border-radius: 999px;
    background: #272d3b;
    color: var(--text);
  }}
  .badge.paid {{ background: rgba(16, 185, 129, 0.18); color: #34d399; }}
  .badge.check {{ background: rgba(245, 158, 11, 0.18); color: #fbbf24; }}
  .meta {{ font-size: 12px; color: var(--muted); margin-bottom: 8px; }}
  .desc {{ font-size: 13px; color: #d5dbe6; margin-bottom: 10px; }}
  .actions {{ display: flex; flex-wrap: wrap; gap: 8px; }}
  button, a.btn {{
    cursor: pointer;
    border: 1px solid var(--border);
    background: #262c38;
    color: var(--text);
    border-radius: 7px;
    padding: 6px 10px;
    font-size: 12px;
    text-decoration: none;
  }}
  button.primary, a.btn.primary {{
    background: var(--accent);
    color: #111;
    border-color: var(--accent);
    font-weight: 600;
  }}
  .toast {{
    position: fixed;
    bottom: 18px;
    right: 18px;
    background: var(--green);
    color: #092118;
    font-weight: 700;
    padding: 9px 14px;
    border-radius: 8px;
    display: none;
  }}
</style>
</head>
<body>
<header>
  <div>
    <h1>{html.escape(board_title)}</h1>
    <div class="sub">{html.escape(profile.name)} · {html.escape(profile.email)}{portfolio_link_html}</div>
  </div>
  <div class="stats">
    <div class="stat"><strong>{summary.get("confirmed_paid", 0)}</strong><span>Confirmed Paid</span></div>
    <div class="stat"><strong>{summary.get("confirmed_paid_with_email", 0)}</strong><span>Paid + Email</span></div>
    <div class="stat"><strong>{summary.get("needs_pay_check", 0)}</strong><span>Verify Pay</span></div>
    <div class="stat"><strong id="appliedCount">{summary.get("applied", 0)}</strong><span>Applied</span></div>
  </div>
</header>
<main>
  <section>
    <h2>{html.escape(xray_heading)}</h2>
    <div class="chips">{xray_html}</div>
  </section>
  <section>
    <h2>2. Direct Paid-Filter Portals</h2>
    <div class="portals">{portal_html}</div>
  </section>
  <section>
    <h2>3. Paid &amp; Verified Lead Queue</h2>
    <div class="controls">
      <input id="searchBox" placeholder="Search role, company, source, or tool..." />
      <select id="payFilter">
        <option value="CONFIRMED_PAID">Confirmed Paid Only ({summary.get("confirmed_paid", 0)})</option>
        <option value="ALL">Confirmed Paid + Verify Pay ({summary.get("confirmed_paid", 0) + summary.get("needs_pay_check", 0)})</option>
      </select>
      <select id="channelFilter">
        <option value="ALL">All Apply Channels</option>
        <option value="EMAIL">Has Direct Email Only</option>
        <option value="PORTAL">Portal / Link Apply</option>
      </select>
    </div>
    <div class="lead-list" id="leadList"></div>
  </section>
</main>
<div class="toast" id="toast">Copied!</div>
<script>
const LEADS = {leads_json};
const STORAGE_KEY = "{storage_key}";
const appliedSet = new Set(JSON.parse(localStorage.getItem(STORAGE_KEY) || "[]"));

function showToast(msg) {{
  const el = document.getElementById("toast");
  el.textContent = msg;
  el.style.display = "block";
  clearTimeout(window.__t);
  window.__t = setTimeout(() => el.style.display = "none", 1600);
}}

async function copyText(txt, label) {{
  try {{
    await navigator.clipboard.writeText(txt);
    showToast("Copied " + label);
  }} catch {{
    prompt("Copy manually:", txt);
  }}
}}

function toggleApplied(id) {{
  if (appliedSet.has(id)) appliedSet.delete(id);
  else appliedSet.add(id);
  localStorage.setItem(STORAGE_KEY, JSON.stringify([...appliedSet]));
  render();
}}

function esc(s) {{
  return String(s || "").replace(/[&<>"']/g, c => ({{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}}[c]));
}}

function render() {{
  const q = document.getElementById("searchBox").value.toLowerCase();
  const pf = document.getElementById("payFilter").value;
  const cf = document.getElementById("channelFilter").value;
  const filtered = LEADS.filter(l => {{
    if (pf === "CONFIRMED_PAID" && l.payStatus !== "CONFIRMED_PAID") return false;
    if (cf === "EMAIL" && !l.email) return false;
    if (cf === "PORTAL" && l.email) return false;
    if (q) {{
      const hay = `${{l.title}} ${{l.company}} ${{l.source}} ${{l.description}} ${{l.matchedProject}}`.toLowerCase();
      if (!hay.includes(q)) return false;
    }}
    return true;
  }});

  document.getElementById("appliedCount").textContent = appliedSet.size;
  const container = document.getElementById("leadList");
  if (!filtered.length) {{
    container.innerHTML = '<div class="meta">No matching leads yet. Run collect or import a CSV/X-Ray batch.</div>';
    return;
  }}

  container.innerHTML = filtered.map((l, idx) => {{
    const isDone = appliedSet.has(l.id) || l.status === "applied";
    const payClass = l.payStatus === "CONFIRMED_PAID" ? "paid" : "check";
    return `
      <div class="lead-card ${{isDone ? "done" : ""}}">
        <div class="lead-top">
          <div class="lead-title">${{esc(l.title)}}</div>
          <div class="badges">
            <span class="badge ${{payClass}}">${{esc(l.payText)}}</span>
            <span class="badge">${{esc(l.matchedProject)}}</span>
            <span class="badge">${{esc(l.source)}}</span>
          </div>
        </div>
        <div class="meta">${{esc(l.company)}} · ${{esc(l.location)}} ${{l.email ? "· Email: " + esc(l.email) : ""}}</div>
        <div class="desc">${{esc(l.description)}}</div>
        <div class="actions">
          ${{l.url ? `<a class="btn primary" href="${{esc(l.url)}}" target="_blank" rel="noopener">Open Posting</a>` : ""}}
          ${{l.mailto ? `<a class="btn primary" href="${{esc(l.mailto)}}">1-Click Mailto</a>` : ""}}
          <button onclick="copyByIdx(${{idx}}, 'shortPitch', 'Short Pitch')">Copy Pitch</button>
          <button onclick="copyByIdx(${{idx}}, 'linkedinNote', 'LinkedIn Note (<=300)')">Copy LinkedIn Note</button>
          <button onclick="copyByIdx(${{idx}}, 'emailBody', 'Full Email')">Copy Email Body</button>
          <button onclick="toggleApplied('${{esc(l.id)}}')">${{isDone ? "Applied ✓" : "Mark Applied"}}</button>
        </div>
      </div>
    `;
  }}).join("");
  window.__currentFiltered = filtered;
}}

function copyByIdx(idx, key, label) {{
  const item = (window.__currentFiltered || [])[idx];
  if (item) copyText(item[key] || "", label);
}}

document.getElementById("searchBox").addEventListener("input", render);
document.getElementById("payFilter").addEventListener("change", render);
document.getElementById("channelFilter").addEventListener("change", render);
render();
</script>
</body>
</html>
"""
    output_path.write_text(html_doc, encoding="utf-8")
    return output_path
