"""Builds dashboard.html: three clickable tabs.

  Profile            your resume, skills and highlights
  Find and shortlist jobs ranked by how well they match your skills, with the full description
  Referrals          for each job: people from your school or past companies, and recruiters
                     or hiring managers with work emails when found
"""
from __future__ import annotations

import html
from datetime import datetime, timezone
from pathlib import Path

import pilot


CSS = """
*{box-sizing:border-box}
body{margin:0;font-family:"Segoe UI",system-ui,sans-serif;background:#f4f3ee;color:#1d2a24}
.wrap{max-width:1080px;margin:0 auto;padding:26px 22px 60px}
h1{font-size:1.6rem;margin:0 0 4px} .sub{color:#6b7470;margin:0 0 20px;font-size:.95rem}
.tabs{display:grid;grid-template-columns:repeat(3,1fr);gap:12px;margin-bottom:24px}
.tab{cursor:pointer;background:#fff;border:2px solid #e3e1d8;border-radius:14px;padding:14px 16px;text-align:left;font:inherit;color:inherit}
.tab:hover{border-color:#9fc7b1}
.tab.on{border-color:#1f7a4d;box-shadow:0 0 0 3px #d8efe2}
.tab .num{display:inline-flex;width:28px;height:28px;border-radius:50%;align-items:center;justify-content:center;color:#fff;background:#c9cdc8;font-weight:700;margin-right:8px;vertical-align:middle}
.tab.done .num{background:#1f7a4d} .tab.on .num{background:#c77a00}
.tab b{font-size:1rem;vertical-align:middle} .tab small{display:block;color:#6b7470;margin:6px 0 0 36px}
.panel{display:none} .panel.on{display:block}
.card{background:#fff;border:1px solid #e3e1d8;border-radius:16px;padding:20px;margin-bottom:16px}
.card h2{font-size:1.1rem;margin:0 0 6px} .meta{color:#6b7470;font-size:.88rem;margin-bottom:10px}
.chips{margin:8px 0} .chip{display:inline-block;font-size:.8rem;padding:4px 10px;border-radius:999px;margin:3px}
.hit{background:#dff3e8;color:#1f7a4d} .miss{background:#f0f0ec;color:#6b7470}
.score{display:inline-block;font-weight:700;padding:4px 12px;border-radius:999px;background:#1f7a4d;color:#fff;font-size:.9rem}
.score.mid{background:#c77a00} .score.low{background:#8a949a}
.row{display:flex;justify-content:space-between;align-items:flex-start;gap:12px;flex-wrap:wrap}
details{margin-top:10px} summary{cursor:pointer;color:#1f7a4d;font-weight:600}
.desc{white-space:pre-wrap;font-size:.88rem;line-height:1.5;background:#fbfbf8;border:1px solid #eeede6;border-radius:10px;padding:12px;margin-top:8px;max-height:420px;overflow:auto}
.person{display:flex;justify-content:space-between;gap:12px;align-items:center;flex-wrap:wrap;padding:10px 0;border-bottom:1px dashed #eeede6}
.person:last-child{border-bottom:0}
.person b{font-size:.96rem} .person small{display:block;color:#6b7470}
.kind{display:inline-block;font-size:.72rem;text-transform:uppercase;letter-spacing:.6px;padding:3px 8px;border-radius:6px;margin-right:6px;background:#eaf1fb;color:#1f4e9c}
.kind.rec{background:#fff1d6;color:#8a5a00}
.email{color:#1f4e9c}
.btns{display:flex;gap:6px;flex-wrap:wrap}
button,.btn{font:inherit;font-size:.82rem;border:1px solid #cfd6d1;background:#fff;color:#1d2a24;border-radius:9px;padding:6px 11px;cursor:pointer;text-decoration:none}
button:hover,.btn:hover{background:#f4f7f5} .btn.primary{background:#1f7a4d;border-color:#1f7a4d;color:#fff}
pre{white-space:pre-wrap;background:#f3f5f8;border-radius:8px;padding:10px;font:inherit;font-size:.86rem;margin:8px 0 0}
.muted{color:#6b7470;font-size:.9rem}
.label{color:#1f4e9c;font-weight:700;font-size:.78rem;text-transform:uppercase;margin:12px 0 4px}
.chipbox{margin:6px 0}
.note{background:#fff4e0;border-left:4px solid #d98200;padding:10px 14px;border-radius:8px;font-size:.9rem;margin-top:14px}
@media(max-width:760px){.tabs{grid-template-columns:1fr}}
"""

JS = """
function show(name){
  document.querySelectorAll('.panel').forEach(p=>p.classList.toggle('on',p.id===name));
  document.querySelectorAll('.tab').forEach(t=>t.classList.toggle('on',t.dataset.tab===name));
  window.scrollTo({top:0,behavior:'smooth'});
}
document.querySelectorAll('.tab').forEach(t=>t.addEventListener('click',()=>show(t.dataset.tab)));
document.addEventListener('click', async (e)=>{
  const b=e.target.closest('[data-copy]'); if(!b) return;
  try{ await navigator.clipboard.writeText(b.dataset.copy); b.textContent='Copied'; }
  catch(err){ b.textContent='Copy failed'; }
  setTimeout(()=>b.textContent=b.dataset.label||'Copy',1400);
});
"""


def esc(value) -> str:
    return html.escape(str(value or ""), quote=True)


def score_class(pct: int) -> str:
    return "" if pct >= 60 else ("mid" if pct >= 30 else "low")


def load_contacts() -> dict[str, list[dict]]:
    """Saved referrers and recruiters, grouped by company slug."""
    grouped: dict[str, list[dict]] = {}
    for kind in ("referrers", "recruiters"):
        for f in (pilot.HOME / kind).glob("*.json"):
            for person in pilot.load_json_list(f):
                grouped.setdefault(f.stem, []).append({**person, "_kind": kind})
    return grouped


def profile_panel(cfg: dict) -> str:
    me = cfg.get("me", {})
    skills = cfg.get("skills", [])
    chips = "".join(f'<span class="chip hit">{esc(s)}</span>' for s in skills)
    highlights = "".join(f"<li>{esc(h)}</li>" for h in me.get("highlights", []))
    past = ", ".join(me.get("past_companies", [])) or "none listed"
    resume = (
        f"{me.get('name', '')}\n{me.get('title', '')} | {me.get('years', '')} years in quality engineering\n\n"
        f"Skills: {', '.join(skills)}\n\n"
        + "\n".join(f"- {h.rstrip('.')}." for h in me.get("highlights", []))
    )
    return f"""
<div class="card">
  <h2>{esc(me.get('name'))}</h2>
  <div class="meta">{esc(me.get('title'))} · {esc(me.get('years'))} years</div>
  <div class="label">Skills ({len(skills)})</div><div class="chipbox">{chips}</div>
  <div class="label">Highlights</div><ul>{highlights}</ul>
  <div class="label">Past companies</div><div>{esc(past)}</div>
  <div class="label">School</div><div>{esc(me.get('school') or 'not set in config')}</div>
  <div class="label">Resume (copy for applications)</div>
  <pre>{esc(resume)}</pre>
  <div class="btns" style="margin-top:8px"><button data-copy="{esc(resume)}" data-label="Copy resume">Copy resume</button></div>
  <div class="note">Edit these in config.json under "me" and "skills", then rerun the search.</div>
</div>"""


def jobs_panel(jobs: list[dict], skills: list[str]) -> str:
    if not jobs:
        return '<div class="card"><p class="muted">No jobs yet. Run the search first.</p></div>'
    cards = []
    for job in sorted(jobs, key=lambda j: j.get("_score", 0), reverse=True):
        matches = set(job.get("_matches", []))
        pct = round(100 * len(matches) / max(len(skills), 1))
        hit = [s for s in skills if s in matches]
        miss = [s for s in skills if s not in matches]
        desc = job.get("description") or "Full description not saved for this job."
        cards.append(f"""
<div class="card">
  <div class="row">
    <div><h2>{esc(job.get('title'))}</h2>
      <div class="meta">{esc(job.get('company'))} · {esc(job.get('location'))} · {esc(job.get('posted'))}</div></div>
    <span class="score {score_class(pct)}">{pct}% match</span>
  </div>
  <div class="label">Matches your skills</div>
  <div class="chipbox">{''.join(f'<span class="chip hit">{esc(s)}</span>' for s in hit) or '<span class="muted">none of your listed skills appear</span>'}</div>
  <div class="label">Not in the posting</div>
  <div class="chipbox">{''.join(f'<span class="chip miss">{esc(s)}</span>' for s in miss[:10])}</div>
  <details><summary>Job description</summary><div class="desc">{esc(desc)}</div></details>
  <div class="btns" style="margin-top:12px">
    <a class="btn primary" target="_blank" href="{esc(job.get('url') or '#')}">Open job posting</a>
  </div>
</div>""")
    return "".join(cards)


def referrals_panel(jobs: list[dict], contacts: dict[str, list[dict]], me: dict) -> str:
    if not jobs:
        return '<div class="card"><p class="muted">Run the search first, then referrals appear here for each job.</p></div>'
    blocks = []
    for job in sorted(jobs, key=lambda j: j.get("_score", 0), reverse=True):
        company = job.get("company") or ""
        title = job.get("title") or ""
        people = contacts.get(pilot.safe_name(company), [])
        rows = []
        for person in people:
            name = person.get("name") or "Contact"
            first = name.split()[0]
            via = (person.get("_via") or "").split(": ", 1)[-1]
            is_rec = person.get("_kind") == "recruiters"
            kind_label = ('<span class="kind rec">Recruiter / hiring</span>' if is_rec
                          else f'<span class="kind">Referrer · {esc(via) or "shared background"}</span>')
            email = person.get("email")
            email_html = (f'<a class="email" href="mailto:{esc(email)}">{esc(email)}</a>'
                          f'{" (verified)" if person.get("email_verified") else ""}'
                          if email else '<span class="muted">no email found</span>')
            note = pilot.build_messages(me, company, title, first, via)["referral_note"]
            rows.append(f"""
<div class="person">
  <div>{kind_label}<b>{esc(name)}</b><small>{esc(person.get('title'))}</small><small>{email_html}</small></div>
  <div class="btns">
    <button data-copy="{esc(note)}" data-label="Copy message">Copy message</button>
    <a class="btn" target="_blank" href="{esc(pilot.linkedin_search_url(name, company))}">Find on LinkedIn</a>
  </div>
</div>""")
        body = "".join(rows) or (
            '<p class="muted">No contacts saved for this company yet. Run: '
            f'<code>python pilot.py enrich --company "{esc(company)}"</code></p>')
        blocks.append(f"""
<div class="card">
  <h2>{esc(title)}</h2>
  <div class="meta">{esc(company)}</div>
  {body}
</div>""")
    return "".join(blocks)


def build_dashboard() -> Path:
    cfg = pilot.load_config()
    me = cfg.get("me", {})
    skills = cfg.get("skills", [])
    jobs = pilot.load_json_list(pilot.HOME / "last_search.json")
    contacts = load_contacts()

    counts = {"jobs": len(jobs), "people": sum(len(v) for v in contacts.values())}
    tabs = [
        ("profile", "Profile", f"{len(skills)} skills", True),
        ("find", "Find and shortlist", f"{counts['jobs']} jobs scored", bool(jobs)),
        ("referrals", "Referrals", f"{counts['people']} people saved", bool(contacts)),
    ]
    tab_html = "".join(
        f'<button class="tab{" done" if done else ""}" data-tab="{key}">'
        f'<span class="num">{"✓" if done else i + 1}</span><b>{esc(label)}</b>'
        f'<small>{esc(sub)}</small></button>'
        for i, (key, label, sub, done) in enumerate(tabs)
    )
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    page = f"""<!DOCTYPE html><html lang="en"><head><meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Job Search Pilot</title><style>{CSS}</style></head><body><div class="wrap">
<h1>Your job search</h1>
<p class="sub">Click a step to open it. Updated {stamp}. Nothing is sent for you.</p>
<div class="tabs">{tab_html}</div>
<section id="profile" class="panel on">{profile_panel(cfg)}</section>
<section id="find" class="panel">{jobs_panel(jobs, skills)}</section>
<section id="referrals" class="panel">{referrals_panel(jobs, contacts, me)}</section>
</div><script>{JS}</script></body></html>"""
    out = pilot.HOME / "dashboard.html"
    out.write_text(page, encoding="utf-8")
    return out
