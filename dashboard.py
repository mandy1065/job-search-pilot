"""Builds dashboard.html: one simple table.

Each row: the job, its match score, the referral contacts at that company,
and the hiring or recruiting contact with name and email.
"""
from __future__ import annotations

import html
from datetime import datetime, timezone
from pathlib import Path

import pilot


CSS = """
body{margin:0;font-family:Segoe UI,Arial,sans-serif;background:#fafafa;color:#222}
main{max-width:1000px;margin:0 auto;padding:28px 20px}
h1{font-size:1.5rem;margin:0 0 4px}
.sub{color:#666;margin:0 0 20px;font-size:.92rem}
table{width:100%;border-collapse:collapse;background:#fff;border:1px solid #e2e2e2}
th,td{text-align:left;vertical-align:top;padding:12px 14px;border-bottom:1px solid #eee;font-size:.93rem}
th{background:#f3f3f3;font-size:.8rem;text-transform:uppercase;letter-spacing:.5px;color:#555}
.job a{color:#1a5fb4;font-weight:600;text-decoration:none}
.job small{display:block;color:#777;margin-top:3px}
.score{font-weight:700}
.person{margin-bottom:8px}
.person b{display:block}
.person small{color:#666}
.none{color:#999}
a.mail{color:#1a5fb4}
"""


def esc(value) -> str:
    return html.escape(str(value or ""), quote=True)


def load_contacts() -> dict[str, dict[str, list[dict]]]:
    """Saved contacts grouped by company slug: {slug: {"referrers": [...], "recruiters": [...]}}."""
    grouped: dict[str, dict[str, list[dict]]] = {}
    for kind in ("referrers", "recruiters"):
        for f in (pilot.HOME / kind).glob("*.json"):
            grouped.setdefault(f.stem, {"referrers": [], "recruiters": []})[kind] = pilot.load_json_list(f)
    return grouped


def referral_cell(people: list[dict]) -> str:
    if not people:
        return '<span class="none">None saved yet</span>'
    rows = []
    for p in people:
        via = (p.get("_via") or "").split(": ", 1)[-1]
        rows.append(
            f'<div class="person"><b>{esc(p.get("name"))}</b>'
            f'<small>{esc(p.get("title"))}{" · " + esc(via) if via else ""}</small></div>'
        )
    return "".join(rows)


def hiring_cell(people: list[dict]) -> str:
    if not people:
        return '<span class="none">None saved yet</span>'
    rows = []
    for p in people:
        email = p.get("email")
        mail = (f'<a class="mail" href="mailto:{esc(email)}">{esc(email)}</a>'
                if email else '<small>no email found</small>')
        rows.append(
            f'<div class="person"><b>{esc(p.get("name"))}</b>'
            f'<small>{esc(p.get("title"))}</small><br>{mail}</div>'
        )
    return "".join(rows)


def build_dashboard() -> Path:
    jobs = pilot.load_json_list(pilot.HOME / "last_search.json")
    contacts = load_contacts()

    rows = []
    for job in sorted(jobs, key=lambda j: j.get("_score", 0), reverse=True):
        company = job.get("company") or ""
        group = contacts.get(pilot.safe_name(company), {"referrers": [], "recruiters": []})
        url = job.get("url") or "#"
        rows.append(
            f'<tr>'
            f'<td class="job"><a href="{esc(url)}" target="_blank">{esc(job.get("title"))}</a>'
            f'<small>{esc(company)} · {esc(job.get("location"))}</small></td>'
            f'<td class="score">{esc(job.get("_score"))}</td>'
            f'<td>{referral_cell(group["referrers"])}</td>'
            f'<td>{hiring_cell(group["recruiters"])}</td>'
            f'</tr>'
        )
    body = "".join(rows) or '<tr><td colspan="4" class="none">No jobs yet. Run search first.</td></tr>'

    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    page = f"""<!DOCTYPE html><html lang="en"><head><meta charset="UTF-8">
<title>Job Search Pilot</title><style>{CSS}</style></head><body><main>
<h1>Jobs, referrals and hiring contacts</h1>
<p class="sub">Updated {stamp}. Score = how many of your skills the job mentions.</p>
<table>
<tr><th>Job</th><th>Score</th><th>Referral (school or past company)</th><th>Hiring contact and email</th></tr>
{body}
</table>
</main></body></html>"""
    out = pilot.HOME / "dashboard.html"
    out.write_text(page, encoding="utf-8")
    return out
