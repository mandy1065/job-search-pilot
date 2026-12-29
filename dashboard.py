"""Builds dashboard.html: a five-step pipeline, then one card per job.

Each job card shows the match score, the job, referral contacts and the hiring contact
side by side. Only what the data supports is shown; unverified links are labelled as such.
"""
from __future__ import annotations

import html
from datetime import datetime, timezone
from pathlib import Path

import pilot


CSS = """
*{box-sizing:border-box}
body{margin:0;font-family:"Segoe UI",system-ui,Arial,sans-serif;background:#f3f5f9;color:#1c2330}
.top{background:#fff;border-bottom:1px solid #e4e8ef;padding:22px 32px}
.top h1{margin:0;font-size:1.5rem}
.top p{margin:4px 0 0;color:#667085;font-size:.9rem}
.wrap{max-width:1180px;margin:0 auto;padding:24px 32px 60px}
.flow{display:grid;grid-template-columns:repeat(5,1fr);gap:0;margin-bottom:28px;align-items:stretch}
.stage{position:relative;color:#fff;padding:16px 16px 18px;margin-right:22px;border-radius:12px;background:linear-gradient(180deg,#3b7cf5,#2559c9);min-height:130px}
.stage:last-child{margin-right:0;background:linear-gradient(180deg,#22a06b,#16794f)}
.stage:not(:last-child)::after{content:"";position:absolute;right:-18px;top:50%;transform:translateY(-50%);border-left:10px solid #8a94a6;border-top:7px solid transparent;border-bottom:7px solid transparent}
.num{width:26px;height:26px;border-radius:50%;background:#fff;color:#2559c9;font-weight:700;display:flex;align-items:center;justify-content:center;font-size:.85rem}
.stage:last-child .num{color:#16794f}
.stage h3{margin:10px 0 4px;font-size:1.05rem}
.stage p{margin:0;font-size:.82rem;opacity:.92;line-height:1.35}
.stage .count{display:inline-block;margin-top:8px;background:rgba(255,255,255,.18);border-radius:999px;padding:2px 9px;font-size:.78rem}
.jobs{display:grid;grid-template-columns:1fr;gap:16px}
.job{background:#fff;border:1px solid #e4e8ef;border-radius:14px;overflow:hidden}
.job-head{display:flex;justify-content:space-between;gap:16px;align-items:flex-start;padding:18px 20px;border-bottom:1px solid #eef1f6}
.job-head h2{margin:0;font-size:1.08rem}
.meta{color:#667085;font-size:.88rem;margin-top:4px}
.pill{font-weight:700;font-size:.85rem;padding:6px 12px;border-radius:999px;white-space:nowrap}
.pill.hi{background:#dff3e8;color:#16794f}
.pill.mid{background:#fff1d6;color:#8a5a00}
.pill.lo{background:#eef0f3;color:#667085}
.job-body{display:grid;grid-template-columns:1.1fr 1fr 1fr;gap:0}
.col{padding:16px 20px;border-right:1px solid #eef1f6}
.col:last-child{border-right:0}
.col h4{margin:0 0 10px;font-size:.74rem;text-transform:uppercase;letter-spacing:.6px;color:#667085}
.chip{display:inline-block;font-size:.78rem;padding:3px 9px;border-radius:999px;margin:2px}
.chip.hit{background:#dff3e8;color:#16794f}
.chip.miss{background:#f0f2f5;color:#667085}
.person{padding:9px 0;border-bottom:1px dashed #eef1f6}
.person:last-child{border-bottom:0}
.person b{display:block;font-size:.95rem}
.person small{display:block;color:#667085;font-size:.82rem;margin-top:2px}
.tag{display:inline-block;font-size:.7rem;color:#9a6a00;background:#fff7e6;border-radius:6px;padding:2px 6px;margin-top:4px}
.email{color:#1a5fb4;font-size:.85rem;word-break:break-all}
.btns{display:flex;gap:6px;flex-wrap:wrap;margin-top:6px}
button,.btn{font:inherit;font-size:.8rem;border:1px solid #d0d6e0;background:#fff;color:#1c2330;border-radius:8px;padding:5px 9px;cursor:pointer;text-decoration:none}
button:hover,.btn:hover{background:#f5f7fb}
details{padding:0 20px 16px}
summary{cursor:pointer;color:#2559c9;font-weight:600;font-size:.9rem;padding-top:12px}
.desc{white-space:pre-wrap;font-size:.87rem;line-height:1.5;color:#2f3a4d;background:#f8f9fc;border-radius:10px;padding:12px;margin-top:8px;max-height:360px;overflow:auto}
.none{color:#98a2b3;font-size:.88rem}
.empty{background:#fff;border:1px dashed #cfd6e2;border-radius:14px;padding:30px;text-align:center;color:#667085}
.foot{margin-top:24px;color:#667085;font-size:.86rem}
@media(max-width:900px){.flow{grid-template-columns:1fr;gap:12px}.stage{margin-right:0}.stage::after{display:none}.job-body{grid-template-columns:1fr}.col{border-right:0;border-bottom:1px solid #eef1f6}}
"""

JS = """
document.addEventListener('click', async (e) => {
  const b = e.target.closest('[data-copy]'); if (!b) return;
  try { await navigator.clipboard.writeText(b.dataset.copy); b.textContent = 'Copied'; }
  catch (err) { b.textContent = 'Copy failed'; }
  setTimeout(() => b.textContent = 'Copy message', 1400);
});
"""


def esc(value) -> str:
    return html.escape(str(value or ""), quote=True)


def load_contacts() -> dict[str, dict[str, list[dict]]]:
    grouped: dict[str, dict[str, list[dict]]] = {}
    for kind in ("referrers", "recruiters"):
        for f in (pilot.HOME / kind).glob("*.json"):
            grouped.setdefault(f.stem, {"referrers": [], "recruiters": []})[kind] = pilot.load_json_list(f)
    return grouped


HIRING_WORDS = ("recruit", "talent", "hiring", "people operations", "hr ")


def review_contacts(group: dict, me: dict) -> dict:
    """Keep only contacts that pass a check before they are shown.

    Referrers: kept only if their name or title mentions one of your past companies or your school.
    The people search cannot confirm a real link, so anyone without a visible match is hidden.
    Hiring contacts: kept only if their title is a recruiting or talent role.
    """
    anchors = [c.lower() for c in me.get("past_companies", []) if c]
    if me.get("school"):
        anchors.append(me["school"].lower())
    referrers = [
        p for p in group.get("referrers", [])
        if any(a in f"{p.get('name', '')} {p.get('title', '')}".lower() for a in anchors)
    ]
    recruiters = [
        p for p in group.get("recruiters", [])
        if any(w in (p.get("title") or "").lower() for w in HIRING_WORDS)
    ]
    return {"referrers": referrers, "recruiters": recruiters}


def score_class(matched: int, total: int) -> str:
    if total == 0 or matched == 0:
        return "lo"
    return "hi" if matched / total >= 0.4 else "mid"


def referral_block(people: list[dict], company: str, me: dict, title: str) -> str:
    if not people:
        return (f'<p class="none">No referrers saved for {esc(company)}.<br>'
                f'Run: <code>python pilot.py enrich --company "{esc(company)}"</code></p>')
    rows = []
    for p in people:
        name = p.get("name") or "Contact"
        first = name.split()[0]
        note = pilot.build_messages(me, company, title, first, "")["referral_note"]
        rows.append(
            f'<div class="person"><b>{esc(name)}</b><small>{esc(p.get("title"))}</small>'
            f'<span class="tag">Connection not verified</span>'
            f'<div class="btns"><button data-copy="{esc(note)}">Copy message</button>'
            f'<a class="btn" target="_blank" href="{esc(pilot.linkedin_search_url(name, company))}">LinkedIn</a></div></div>'
        )
    return "".join(rows)


def hiring_block(people: list[dict]) -> str:
    if not people:
        return '<p class="none">No hiring contact saved yet.</p>'
    rows = []
    for p in people:
        email = p.get("email")
        mail = (f'<a class="email" href="mailto:{esc(email)}">{esc(email)}</a>'
                + (" <small>verified</small>" if p.get("email_verified") else ""))
        if not email:
            mail = '<small>no email found</small>'
        rows.append(f'<div class="person"><b>{esc(p.get("name"))}</b>'
                    f'<small>{esc(p.get("title"))}</small>{mail}</div>')
    return "".join(rows)


def job_card(job: dict, skills: list[str], contacts: dict, me: dict) -> str:
    company = job.get("company") or ""
    title = job.get("title") or ""
    matches = set(job.get("_matches", []))
    matched = [s for s in skills if s in matches]
    missing = [s for s in skills if s not in matches]
    total = len(skills)
    group = review_contacts(contacts.get(pilot.safe_name(company), {"referrers": [], "recruiters": []}), me)
    desc = job.get("description") or "The full job text was not saved for this job."
    chips_hit = "".join(f'<span class="chip hit">{esc(s)}</span>' for s in matched) or '<span class="none">No listed skills appear in this posting.</span>'
    chips_miss = "".join(f'<span class="chip miss">{esc(s)}</span>' for s in missing[:8])
    return f"""
<article class="job">
  <div class="job-head">
    <div><h2>{esc(title)}</h2>
      <div class="meta">{esc(company)} · {esc(job.get('location'))} · {esc(job.get('posted'))}</div></div>
    <span class="pill {score_class(len(matched), total)}">{len(matched)} of {total} skills</span>
  </div>
  <div class="job-body">
    <div class="col"><h4>Your skills in this job</h4>{chips_hit}<h4 style="margin-top:12px">Not in this posting</h4>{chips_miss}
      <div style="margin-top:12px"><a class="btn" target="_blank" href="{esc(job.get('url') or '#')}">Open job posting</a></div></div>
    <div class="col"><h4>Referrers</h4>{referral_block(group['referrers'], company, me, title)}</div>
    <div class="col"><h4>Hiring contact</h4>{hiring_block(group['recruiters'])}</div>
  </div>
  <details><summary>Job description</summary><div class="desc">{esc(desc)}</div></details>
</article>"""


def build_dashboard() -> Path:
    cfg = pilot.load_config()
    me = cfg.get("me", {})
    skills = cfg.get("skills", [])
    jobs = pilot.load_json_list(pilot.HOME / "last_search.json")
    contacts = load_contacts()

    ranked = sorted(jobs, key=lambda j: j.get("_score", 0), reverse=True)
    with_referrers = sum(1 for j in ranked if contacts.get(pilot.safe_name(j.get("company") or ""), {}).get("referrers"))
    with_hiring = sum(1 for j in ranked if contacts.get(pilot.safe_name(j.get("company") or ""), {}).get("recruiters"))

    stages = [
        ("1", "Find", "Jobs from LinkedIn and company job boards", f"{len(jobs)} jobs"),
        ("2", "Filter", "Ranked by how many of your skills they mention", f"{sum(1 for j in ranked if j.get('_score'))} matched"),
        ("3", "Find referrers", "People from your school or past companies", f"{with_referrers} jobs with referrers"),
        ("4", "Prepare", "Hiring contacts and job details, ready to act on", f"{with_hiring} jobs with a hiring contact"),
        ("5", "You", "Copy a message, check it, and send it yourself", "Nothing is sent for you"),
    ]
    flow = "".join(
        f'<div class="stage"><div class="num">{n}</div><h3>{esc(t)}</h3><p>{esc(d)}</p>'
        f'<span class="count">{esc(c)}</span></div>'
        for n, t, d, c in stages
    )

    cards = "".join(job_card(j, skills, contacts, me) for j in ranked) or \
        '<div class="empty"><h3>No jobs yet</h3><p>Run <code>python pilot.py search</code> first.</p></div>'

    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    page = f"""<!DOCTYPE html><html lang="en"><head><meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Job Search Pilot</title><style>{CSS}</style></head><body>
<header class="top"><h1>Job Search Pilot</h1><p>Updated {stamp}. Nothing is sent or submitted for you.</p></header>
<main class="wrap">
<div class="flow">{flow}</div>
<div class="jobs">{cards}</div>
<p class="foot">Referrer links are not verified: check each profile before you message. Emails are shown only when found.</p>
</main><script>{JS}</script></body></html>"""
    out = pilot.HOME / "dashboard.html"
    out.write_text(page, encoding="utf-8")
    return out
