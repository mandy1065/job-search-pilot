"""Job Search Pilot: find jobs that fit, find people who can refer you, and
write a job board page. Uses the Monid CLI for data. Standard library only.

Nothing is sent or submitted. You read the board and act yourself.
"""
from __future__ import annotations

import argparse
import html
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

HOME = Path(os.environ.get("PILOT_HOME", Path.home() / "pilot-home"))
MONID = os.environ.get("MONID_BIN") or shutil.which("monid") or "monid"
MAX_SPEND_PER_RUN = 0.50  # USD, stop searching once this is reached


# ---------- Monid helpers ----------

def monid_run(provider: str, endpoint: str, body: dict) -> dict:
    """Run one Monid endpoint and return its output dict. Raises on failure."""
    env = dict(os.environ, NO_COLOR="1", PYTHONUTF8="1")
    proc = subprocess.run(
        [MONID, "run", "-p", provider, "-e", endpoint, "-j", "-i", json.dumps(body)],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=300, env=env,
    )
    try:
        data = json.loads(proc.stdout)
    except json.JSONDecodeError:
        raise RuntimeError((proc.stderr or proc.stdout or "no output").strip()[:300])
    cost = float((data.get("cost") or {}).get("value") or 0)
    return {"output": data.get("output") or {}, "cost": cost}


def monid_balance() -> float:
    env = dict(os.environ, NO_COLOR="1")
    proc = subprocess.run([MONID, "balance"], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", env=env, timeout=60)
    m = re.search(r"\$([0-9.]+)", proc.stdout)
    return float(m.group(1)) if m else 0.0


# ---------- config ----------

def load_config() -> dict:
    path = HOME / "config.json"
    if not path.exists():
        sys.exit(f"No config at {path}. Run: python pilot.py init")
    return json.loads(path.read_text(encoding="utf-8"))


def save_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


# ---------- commands ----------

def cmd_init(_args) -> None:
    HOME.mkdir(parents=True, exist_ok=True)
    path = HOME / "config.json"
    if path.exists():
        print(f"Config already exists: {path}")
        return
    example = Path(__file__).with_name("config.example.json")
    path.write_text(example.read_text(encoding="utf-8"), encoding="utf-8")
    print(f"Created {path}. Edit it with your roles, places and skills, then run: python pilot.py search")


def score_job(job: dict, cfg: dict) -> tuple[int, list[str]]:
    """Count how many of your skills appear in the job text. Return score and matches."""
    text = f"{job.get('title', '')} {job.get('description') or ''}".lower()
    hits = [s for s in cfg.get("skills", []) if s.lower() in text]
    return len(hits), hits


def excluded(job: dict, cfg: dict) -> str | None:
    text = f"{job.get('title', '')} {job.get('company', '')}".lower()
    for word in cfg.get("exclude_words", []):
        if word.lower() in text:
            return f"excluded word: {word}"
    return None


def cmd_search(args) -> None:
    cfg = load_config()
    HOME.mkdir(parents=True, exist_ok=True)
    seen_path = HOME / "seen.json"
    seen = set(json.loads(seen_path.read_text(encoding="utf-8"))) if seen_path.exists() else set()

    balance = monid_balance()
    print(f"Monid balance: ${balance:.2f}")
    if balance < 0.05:
        sys.exit("Balance too low. Top up at https://app.monid.ai, then run again.")

    spent = 0.0
    jobs: dict[str, dict] = {}
    for role in cfg["roles"]:
        for place in cfg["locations"]:
            if spent >= MAX_SPEND_PER_RUN:
                print("Stopped: reached the per-run spend limit.")
                break
            try:
                res = monid_run("crawl4ai", "/linkedin/jobs", {
                    "query": role, "location": place, "posted": cfg.get("posted", "week"),
                    "limit": cfg.get("per_search_limit", 15), "with_description": True,
                })
            except RuntimeError as err:
                print(f"  skipped {role} / {place}: {err}")
                continue
            spent += res["cost"]
            for row in res["output"].get("rows", []):
                key = str(row.get("job_id") or row.get("url"))
                if key and key not in seen:
                    jobs.setdefault(key, row)

    ranked = []
    for key, job in jobs.items():
        why_not = excluded(job, cfg)
        if why_not:
            continue
        n, hits = score_job(job, cfg)
        ranked.append({**job, "_key": key, "_score": n, "_matches": hits})
    ranked.sort(key=lambda j: j["_score"], reverse=True)
    top = ranked[: cfg.get("shortlist_size", 10)]

    seen.update(jobs.keys())
    seen_path.write_text(json.dumps(sorted(seen)), encoding="utf-8")
    save_json(HOME / "last_search.json", top)
    print(f"Found {len(jobs)} new jobs, shortlisted {len(top)}. Spent ${spent:.4f}.")
    for j in top:
        print(f"  [{j['_score']}] {j.get('title')} at {j.get('company')} - {j.get('url')}")
    print("Next: python pilot.py board")


def cmd_people(args) -> None:
    cfg = load_config()
    res = monid_run("jobspipe", "/enrich/people", {
        "q": f"{args.company} recruiter or talent acquisition or hiring manager for {cfg['roles'][0]}",
        "title": ["Recruiter", "Technical Recruiter", "Talent Acquisition", "Engineering Manager", "QA Manager"],
        "limit": args.limit,
    })
    people = res["output"].get("people", [])
    print(json.dumps(people, indent=2, ensure_ascii=False))
    print(f"Cost ${res['cost']:.4f}")


def cmd_email(args) -> None:
    items = [{"full_name": n, "domain": args.domain} for n in args.name]
    res = monid_run("jobspipe", "/enrich/email", {"items": items})
    print(json.dumps(res["output"].get("results", []), indent=2, ensure_ascii=False))
    print(f"Cost ${res['cost']:.4f}")


def cmd_board(_args) -> None:
    path = HOME / "last_search.json"
    if not path.exists():
        sys.exit("Nothing to show. Run: python pilot.py search")
    jobs = json.loads(path.read_text(encoding="utf-8"))
    rows = []
    for j in jobs:
        rows.append(
            f"<tr><td><span class=\"score\">{j['_score']}</span></td>"
            f"<td><a href=\"{html.escape(j.get('url') or '#')}\" target=\"_blank\">{html.escape(j.get('title') or '')}</a>"
            f"<div class=\"note\">Matches: {html.escape(', '.join(j['_matches']) or 'none listed')}</div></td>"
            f"<td>{html.escape(j.get('company') or '')}</td>"
            f"<td>{html.escape(j.get('location') or '')}</td>"
            f"<td>{html.escape(j.get('posted') or '')}</td></tr>"
        )
    rows = "\n".join(rows)
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    page = f"""<!DOCTYPE html><html lang="en"><head><meta charset="UTF-8">
<title>Pilot board</title>
<style>
body{{font-family:Segoe UI,system-ui,sans-serif;background:#0f1419;margin:0;color:#e6edf3}}
header{{padding:28px 32px;border-bottom:1px solid #26303b}}
header h1{{margin:0;font-size:1.6rem;letter-spacing:.5px}}
header p{{margin:6px 0 0;color:#8b98a5;font-size:.9rem}}
main{{padding:24px 32px}}
table{{width:100%;border-collapse:collapse}}
th,td{{text-align:left;padding:12px 10px;border-bottom:1px solid #26303b;font-size:.95rem}}
th{{color:#8b98a5;font-weight:600;text-transform:uppercase;font-size:.75rem;letter-spacing:.8px}}
a{{color:#56c2ff;text-decoration:none}} a:hover{{text-decoration:underline}}
.score{{display:inline-block;min-width:28px;text-align:center;padding:4px 8px;border-radius:999px;background:#1d3b2a;color:#7ee2a8;font-weight:600}}
.note{{color:#8b98a5;font-size:.85rem}}
</style></head><body>
<header><h1>Pilot board</h1><p>Updated {stamp}. Nothing has been sent or submitted.</p></header>
<main><table>
<tr><th>Score</th><th>Role</th><th>Company</th><th>Where</th><th>Posted</th></tr>
{rows or '<tr><td colspan="5">No jobs this time.</td></tr>'}
</table>
<p class="note">Check each posting, then reach out yourself.</p></main></body></html>"""
    out = HOME / "board.html"
    out.write_text(page, encoding="utf-8")
    print(f"Board written: {out}")
    if os.name == "nt":
        os.startfile(out)  # type: ignore[attr-defined]


def cmd_recruiters(args) -> None:
    """Find talent acquisition staff at a company and look up their work emails.

    Keeps only people whose company matches the one you named. Emails are looked up
    only on the company domain you give with --domain (e.g. rangegroup.com).
    """
    balance = monid_balance()
    if balance < 0.05:
        sys.exit("Balance too low. Top up at https://app.monid.ai, then run again.")

    search_cost = args.limit * PEOPLE_PRICE_PER_RESULT
    if search_cost > MAX_SPEND_PER_RUN:
        sys.exit(f"Lower --limit: {args.limit} people could cost up to ${search_cost:.2f}.")

    res = monid_run("jobspipe", "/enrich/people", {
        "q": f"talent acquisition recruiter or hiring manager at {args.company}",
        "title": ["Talent Acquisition", "Technical Recruiter", "Recruiter", "Talent Acquisition Manager"],
        "limit": args.limit,
    })
    spent = res["cost"]
    people = [p for p in res["output"].get("people", []) if same_company(p.get("company", ""), args.company)]
    people = people[: args.max_contacts]

    contacts = []
    if args.domain and people:
        items = [{"full_name": p["name"], "domain": args.domain} for p in people if p.get("name")]
        mail = monid_run("jobspipe", "/enrich/email", {"items": items})
        spent += mail["cost"]
        for person, result in zip(people, mail["output"].get("results", [])):
            contacts.append({**person, "email": result.get("value"),
                             "email_verified": result.get("verified", False),
                             "email_status": result.get("status")})
    else:
        contacts = people

    out = HOME / "recruiters" / f"{safe_name(args.company)}.json"
    save_json(out, contacts)
    print(json.dumps(contacts, indent=2, ensure_ascii=False))
    print(f"Found {len(contacts)} at {args.company}. Spent ${spent:.4f}. Saved to {out}")
    if contacts:
        cmd_report(type("A", (), {"company": args.company})())


def cmd_report(args) -> None:
    """Build one HTML page for a company from its saved referrer and recruiter results."""
    slug = safe_name(args.company)
    referrers = load_json_list(HOME / "referrers" / f"{slug}.json")
    recruiters = load_json_list(HOME / "recruiters" / f"{slug}.json")
    if not referrers and not recruiters:
        sys.exit(f"No saved results for {args.company}. Run 'referrers' or 'recruiters' first.")

    def esc(value) -> str:
        return html.escape(str(value or ""))

    def card(person: dict, tag: str) -> str:
        email = person.get("email")
        email_html = (f'<a href="mailto:{esc(email)}">{esc(email)}</a>' if email
                      else '<span class="muted">no verified email found</span>')
        return (
            f'<div class="card"><div class="tag">{esc(tag)}</div>'
            f'<h3>{esc(person.get("name"))}</h3>'
            f'<p>{esc(person.get("title"))}</p>'
            f'<p>{email_html}</p></div>'
        )

    ref_cards = "".join(card(p, p.get("_via", "shared background")) for p in referrers) or \
        '<p class="muted">No referrers found yet.</p>'
    rec_cards = "".join(card(p, "Recruiter") for p in recruiters) or \
        '<p class="muted">No recruiters found yet.</p>'
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    page = f"""<!DOCTYPE html><html lang="en"><head><meta charset="UTF-8">
<title>{esc(args.company)} contacts</title>
<style>
body{{font-family:Segoe UI,system-ui,sans-serif;background:#f7f8fa;margin:0;color:#1d2430}}
header{{background:#1f4e9c;color:#fff;padding:24px 32px}}
header h1{{margin:0;font-size:1.6rem}} header p{{margin:6px 0 0;opacity:.9;font-size:.9rem}}
main{{padding:24px 32px;max-width:960px;margin:0 auto}}
h2{{color:#1f4e9c;margin-top:28px}}
.grid{{display:grid;grid-template-columns:repeat(auto-fill,minmax(260px,1fr));gap:14px}}
.card{{background:#fff;border-radius:10px;padding:16px 18px;box-shadow:0 1px 3px rgba(0,0,0,.08)}}
.card h3{{margin:4px 0}} .card p{{margin:4px 0;font-size:.92rem}}
.tag{{font-size:.72rem;text-transform:uppercase;letter-spacing:.6px;color:#1f4e9c;font-weight:700}}
.muted{{color:#7a8390}} a{{color:#1f4e9c}}
.note{{background:#fff4e0;border-left:4px solid #d98200;padding:12px 16px;border-radius:6px;font-size:.9rem}}
</style></head><body>
<header><h1>{esc(args.company)}: who to contact</h1><p>Updated {stamp}. Nothing has been sent for you.</p></header>
<main>
<h2>Referrers (school or past company)</h2>
<div class="grid">{ref_cards}</div>
<h2>Recruiters and hiring contacts</h2>
<div class="grid">{rec_cards}</div>
<p class="note">Read each person's profile, then send your own note. Check emails before you send.</p>
</main></body></html>"""
    out = HOME / "reports" / f"{slug}.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page, encoding="utf-8")
    print(f"Report written: {out}")
    if os.name == "nt":
        os.startfile(out)  # type: ignore[attr-defined]


def linkedin_search_url(name: str, company: str) -> str:
    """A LinkedIn people search for this person at this company. Not a guessed profile."""
    from urllib.parse import quote
    return f"https://www.linkedin.com/search/results/people/?keywords={quote(f'{name} {company}')}"


def tailored_resume(me: dict, skills: list[str], job_text: str) -> list[str]:
    """Skills the job mentions come first. Only facts from your config are used."""
    text = job_text.lower()
    ordered = sorted(skills, key=lambda s: (s.lower() not in text, skills.index(s)))
    return ordered


def cmd_packet(args) -> None:
    """One HTML page for a job: tailored resume summary, a message per contact, LinkedIn search links."""
    cfg = load_config()
    me = cfg.get("me", {})
    if not me.get("name"):
        sys.exit("Add your details under \"me\" in config.json first.")
    slug = safe_name(args.company)
    contacts = load_json_list(HOME / "referrers" / f"{slug}.json") + \
        load_json_list(HOME / "recruiters" / f"{slug}.json")
    job_text = " ".join([args.title, args.description or ""])
    skills = tailored_resume(me, cfg.get("skills", []), job_text)

    def esc(v) -> str:
        return html.escape(str(v or ""))

    skill_tags = "".join(f'<span class="tag">{esc(s)}</span>' for s in skills)
    highlights = "".join(f"<li>{esc(h)}</li>" for h in me.get("highlights", []))
    message_blocks = []
    for person in contacts:
        name = person.get("name") or "there"
        first = name.split()[0]
        via = person.get("_via")
        note = build_messages(me, args.company, args.title, first, via.split(": ", 1)[-1] if via else "")
        link = linkedin_search_url(name, args.company)
        message_blocks.append(
            f'<div class="card"><h3>{esc(name)}</h3><p>{esc(person.get("title"))}</p>'
            f'<p><a href="{esc(link)}" target="_blank">Find {esc(name)} on LinkedIn</a></p>'
            f'<p class="label">Referral note</p><pre>{esc(note["referral_note"])}</pre>'
            f'<p class="label">Email</p><pre>{esc(note["email"])}</pre></div>'
        )
    people_html = "".join(message_blocks) or '<p class="muted">No contacts saved yet. Run referrers or recruiters first.</p>'
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    page = f"""<!DOCTYPE html><html lang="en"><head><meta charset="UTF-8">
<title>{esc(args.title)} at {esc(args.company)}</title>
<style>
body{{font-family:Segoe UI,system-ui,sans-serif;background:#f7f8fa;margin:0;color:#1d2430}}
header{{background:#1f4e9c;color:#fff;padding:24px 32px}} header h1{{margin:0;font-size:1.5rem}}
header p{{margin:6px 0 0;opacity:.9;font-size:.9rem}}
main{{padding:24px 32px;max-width:960px;margin:0 auto}}
h2{{color:#1f4e9c;margin-top:28px}}
.card{{background:#fff;border-radius:10px;padding:16px 18px;margin-bottom:14px;box-shadow:0 1px 3px rgba(0,0,0,.08)}}
.card h3{{margin:0 0 4px}} .card p{{margin:4px 0;font-size:.92rem}}
pre{{white-space:pre-wrap;background:#f3f5f8;border-radius:6px;padding:10px;font-size:.88rem;font-family:inherit}}
.label{{color:#1f4e9c;font-weight:700;font-size:.8rem;text-transform:uppercase;margin-top:10px!important}}
.tag{{display:inline-block;background:#eaf1fb;color:#1f4e9c;border-radius:999px;padding:3px 10px;margin:3px;font-size:.85rem}}
.muted{{color:#7a8390}} a{{color:#1f4e9c}}
.note{{background:#fff4e0;border-left:4px solid #d98200;padding:12px 16px;border-radius:6px;font-size:.9rem}}
</style></head><body>
<header><h1>{esc(args.title)} at {esc(args.company)}</h1><p>Updated {stamp}. Nothing has been sent for you.</p></header>
<main>
<h2>Your resume for this job</h2>
<div class="card"><h3>{esc(me.get("name"))}</h3><p>{esc(me.get("title"))} &middot; {esc(me.get("years"))} years</p>
<p class="label">Skills for this job (matches first)</p><div>{skill_tags}</div>
<p class="label">Highlights</p><ul>{highlights}</ul>
<p class="muted">Built only from your config. For the full resume, use your own file.</p></div>
<h2>Contacts and messages</h2>
{people_html}
<p class="note">Open each LinkedIn search, find the right person, then send your own note. Check every email before you send.</p>
</main></body></html>"""
    out = HOME / "packets" / f"{slug}-{safe_name(args.title)}.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page, encoding="utf-8")
    print(f"Packet written: {out}")
    if os.name == "nt":
        os.startfile(out)  # type: ignore[attr-defined]


def load_json_list(path: Path) -> list:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else []


def cmd_referrers(args) -> None:
    """Find people at a company who share your school or a past employer."""
    cfg = load_config()
    me = cfg.get("me", {})
    affiliations = [("school", me.get("school"))] + [("past company", c) for c in me.get("past_companies", [])]
    affiliations = [(kind, name) for kind, name in affiliations if name]
    if not affiliations:
        sys.exit("Add your school and past companies under \"me\" in config.json first.")

    balance = monid_balance()
    if balance < 0.05:
        sys.exit("Balance too low. Top up at https://app.monid.ai, then run again.")

    found: dict[str, dict] = {}
    spent = 0.0
    for kind, name in affiliations:
        worst_case = args.limit * PEOPLE_PRICE_PER_RESULT
        if spent + worst_case > MAX_SPEND_PER_RUN:
            print(f"Stopped before the next search: it could cost up to ${worst_case:.2f} more "
                  f"and would pass the ${MAX_SPEND_PER_RUN:.2f} per-run limit. Spent ${spent:.4f}.")
            break
        if kind == "school":
            q = f"people who work at {args.company} and studied at {name}"
        else:
            q = f"people who work at {args.company} and previously worked at {name}"
        try:
            res = monid_run("jobspipe", "/enrich/people", {"q": q, "limit": args.limit})
        except RuntimeError as err:
            print(f"  skipped {kind} {name}: {err}")
            continue
        spent += res["cost"]
        for person in res["output"].get("people", []):
            if not same_company(person.get("company", ""), args.company):
                continue
            key = (person.get("name") or "").lower()
            if key and key not in found:
                found[key] = {**person, "_via": f"{kind}: {name}"}

    results = list(found.values())
    out = HOME / "referrers" / f"{safe_name(args.company)}.json"
    save_json(out, results)
    print(json.dumps(results, indent=2, ensure_ascii=False))
    print(f"Found {len(results)} people. Spent ${spent:.4f}. Saved to {out}")
    if results:
        cmd_report(type("A", (), {"company": args.company})())


PEOPLE_PRICE_PER_RESULT = 0.0882  # USD, jobspipe /enrich/people


def norm_company(name: str) -> str:
    """Lowercase, drop punctuation and legal suffixes, so 'Range, Inc.' matches 'Range'."""
    text = re.sub(r"[^a-z0-9 ]+", " ", (name or "").lower())
    words = [w for w in text.split() if w not in {"inc", "llc", "ltd", "corp", "corporation", "co", "limited", "the"}]
    return " ".join(words)


def same_company(person_company: str, wanted: str) -> bool:
    return norm_company(person_company) == norm_company(wanted)


def safe_name(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9]+", "-", text).strip("-").lower() or "company"


def build_messages(me: dict, company: str, role: str, contact: str, via: str) -> dict:
    """Write a referral note and a short email from settings only. Nothing is invented."""
    first = (contact or "there").split()[0]
    highlights = me.get("highlights", [])
    proof = highlights[0].rstrip(".") + "." if highlights else ""
    shared = f" We also share {via}, so I thought I'd reach out." if via else ""
    note = (
        f"Hi {first}, I'm {me.get('name', '')}, a {me.get('title', '')} with {me.get('years', '')} years "
        f"in quality engineering. I saw the {role} role at {company} and I'd value your view on it. "
        f"{proof}{shared} Would you be open to a quick chat "
        f"or a referral? Thanks, {me.get('name', '')}"
    )
    email = (
        f"Subject: {role} at {company}\n\n"
        f"Hi {first},\n\n"
        f"I'm {me.get('name', '')}, a {me.get('title', '')} with {me.get('years', '')} years of experience. "
        f"I'm applying for the {role} role at {company}. {proof}\n\n"
        + (f"We share {via}, and I'd appreciate a short chat or a referral if you think it fits.\n\n" if via else "I'd appreciate a short chat or a referral if you think it fits.\n\n") +
        f"Thank you,\n{me.get('name', '')}"
    )
    return {"referral_note": note, "email": email}


def cmd_message(args) -> None:
    cfg = load_config()
    me = cfg.get("me", {})
    if not me.get("name"):
        sys.exit("Add your name, title, years and highlights under \"me\" in config.json first.")
    via = args.via or ""
    msgs = build_messages(me, args.company, args.role, args.contact, via)
    out = HOME / "messages" / f"{safe_name(args.company)}.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    body = (
        f"# {args.role} at {args.company}\n\n"
        f"Contact: {args.contact or 'not set'}\n\n"
        f"## Referral note (LinkedIn or direct)\n\n{msgs['referral_note']}\n\n"
        f"## Email\n\n{msgs['email']}\n\n"
        "Review, edit, and send these yourself.\n"
    )
    out.write_text(body, encoding="utf-8")
    print(body)
    print(f"Saved to {out}")


DASHBOARD_CSS = """
*{box-sizing:border-box}
body{margin:0;font-family:"Segoe UI",system-ui,sans-serif;background:#f4f3ee;color:#1d2a24}
.wrap{max-width:1100px;margin:0 auto;padding:28px 24px 60px}
h1{font-size:1.6rem;margin:0 0 4px} .sub{color:#6b7470;margin:0 0 22px;font-size:.95rem}
.steps{display:grid;grid-template-columns:repeat(4,1fr);gap:14px;margin-bottom:30px}
.step{background:#fff;border:1px solid #e3e1d8;border-radius:14px;padding:16px;text-align:center}
.step .dot{width:34px;height:34px;border-radius:50%;margin:0 auto 8px;display:flex;align-items:center;justify-content:center;color:#fff;font-weight:700}
.step.done .dot{background:#1f7a4d} .step.now .dot{background:#c77a00} .step.todo .dot{background:#c9cdc8;color:#fff}
.step.now{border-color:#1f7a4d;box-shadow:0 0 0 2px #d8efe2}
.step b{display:block;font-size:1rem} .step small{color:#6b7470}
.pill{display:inline-block;font-size:.75rem;padding:3px 9px;border-radius:999px;margin-top:6px}
.pill.ok{background:#dff3e8;color:#1f7a4d} .pill.now{background:#fff1d6;color:#8a5a00} .pill.todo{background:#eeeeea;color:#6b7470}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(480px,1fr));gap:18px}
.job{background:#fff;border:1px solid #e3e1d8;border-radius:16px;padding:20px}
.job-top{display:flex;gap:16px;align-items:flex-start;justify-content:space-between}
.job h2{font-size:1.1rem;margin:0 0 4px} .meta{color:#6b7470;font-size:.88rem}
.ring{flex:none;width:62px;height:62px;border-radius:50%;display:flex;flex-direction:column;align-items:center;justify-content:center;font-weight:700;color:#1f7a4d;background:conic-gradient(#1f7a4d calc(var(--p)*1%),#e6ebe7 0)}
.ring span{background:#fff;border-radius:50%;width:48px;height:48px;display:flex;align-items:center;justify-content:center;font-size:.9rem}
.chips{margin:12px 0 4px} .chip{display:inline-block;font-size:.78rem;padding:4px 9px;border-radius:999px;margin:3px}
.chip.hit{background:#dff3e8;color:#1f7a4d} .chip.miss{background:#f0f0ec;color:#7a837e}
.sec{margin-top:14px;border-top:1px solid #eeede6;padding-top:12px}
.sec h3{font-size:.8rem;text-transform:uppercase;letter-spacing:.7px;color:#6b7470;margin:0 0 8px}
.person{display:flex;justify-content:space-between;gap:10px;align-items:center;padding:8px 0;border-bottom:1px dashed #eeede6}
.person:last-child{border-bottom:0} .person b{font-size:.95rem} .person small{color:#6b7470;display:block}
.btns{display:flex;gap:6px;flex-wrap:wrap;justify-content:flex-end}
button,.btn{font:inherit;font-size:.82rem;border:1px solid #cfd6d1;background:#fff;color:#1d2a24;border-radius:9px;padding:6px 10px;cursor:pointer;text-decoration:none}
button:hover,.btn:hover{background:#f4f7f5} .btn.primary{background:#1f7a4d;border-color:#1f7a4d;color:#fff}
.resume{width:100%;min-height:150px;font:inherit;font-size:.84rem;border:1px solid #cfd6d1;border-radius:10px;padding:10px;background:#fbfbf8;margin-top:6px}
.empty{color:#6b7470;font-size:.9rem;padding:8px 0}
.foot{margin-top:28px;color:#6b7470;font-size:.85rem}
@media(max-width:760px){.steps{grid-template-columns:1fr 1fr}.grid{grid-template-columns:1fr}}
"""

DASHBOARD_JS = """
document.addEventListener('click', async (e) => {
  const b = e.target.closest('[data-copy]');
  if (!b) return;
  try { await navigator.clipboard.writeText(b.dataset.copy); b.textContent = 'Copied'; }
  catch (err) { b.textContent = 'Select text'; }
  setTimeout(() => b.textContent = b.dataset.label || 'Copy', 1400);
});
"""


def build_dashboard() -> Path:
    """One page: step bar, then each job scored against your skills, with referrals, messages,
    LinkedIn links and a tailored resume you can copy."""
    cfg = load_config()
    me = cfg.get("me", {})
    skills = cfg.get("skills", [])
    jobs = load_json_list(HOME / "last_search.json")

    contacts: dict[str, list] = {}
    for folder in ("referrers", "recruiters"):
        for f in (HOME / folder).glob("*.json"):
            contacts.setdefault(f.stem, []).extend(load_json_list(f))

    def esc(v) -> str:
        return html.escape(str(v or ""), quote=True)

    jobs_sorted = sorted(jobs, key=lambda j: j.get("_score", 0), reverse=True)
    cards = []
    for job in jobs_sorted:
        company = job.get("company") or ""
        title = job.get("title") or ""
        matches = set(job.get("_matches", []))
        pct = round(100 * len(matches) / max(len(skills), 1))
        ordered = sorted(skills, key=lambda s: (s not in matches, skills.index(s)))
        chips = "".join(
            f'<span class="chip {"hit" if s in matches else "miss"}">{esc(s)}</span>' for s in ordered
        )

        people_html = []
        for person in contacts.get(safe_name(company), []):
            name = person.get("name") or "Contact"
            first = name.split()[0]
            via = (person.get("_via") or "").split(": ", 1)[-1]
            note = build_messages(me, company, title, first, via)["referral_note"]
            people_html.append(
                f'<div class="person"><div><b>{esc(name)}</b>'
                f'<small>{esc(person.get("title"))}{" · via " + esc(via) if via else ""}</small></div>'
                f'<div class="btns">'
                f'<button data-copy="{esc(note)}" data-label="Copy message">Copy message</button>'
                f'<a class="btn" target="_blank" href="{esc(linkedin_search_url(name, company))}">LinkedIn</a>'
                f'</div></div>'
            )
        referrals = "".join(people_html) or '<p class="empty">No contacts yet. Run referrers or recruiters for this company.</p>'

        resume = (
            f"{me.get('name', '')}\n{me.get('title', '')} | {me.get('years', '')} years in quality engineering\n\n"
            f"Skills for {title}: {', '.join(ordered[:12])}\n\n"
            + "\n".join(f"- {h.rstrip('.')}." for h in me.get("highlights", []))
        )
        url = job.get("url") or "#"
        cards.append(
            f'<article class="job">'
            f'<div class="job-top"><div><h2>{esc(title)}</h2>'
            f'<div class="meta">{esc(company)} · {esc(job.get("location"))} · {esc(job.get("posted"))}</div></div>'
            f'<div class="ring" style="--p:{pct}"><span>{pct}%</span></div></div>'
            f'<div class="chips">{chips}</div>'
            f'<div class="sec"><h3>Referrals and recruiters</h3>{referrals}</div>'
            f'<div class="sec"><h3>ATS resume for this job</h3>'
            f'<textarea class="resume" readonly>{esc(resume)}</textarea>'
            f'<div class="btns" style="margin-top:8px">'
            f'<button data-copy="{esc(resume)}" data-label="Copy resume">Copy resume</button>'
            f'<a class="btn primary" target="_blank" href="{esc(url)}">Open job</a></div></div>'
            f'</article>'
        )

    has_jobs = bool(jobs)
    has_contacts = bool(contacts)
    steps = [
        ("done", "Profile", f"{len(skills)} skills"),
        ("done" if has_jobs else "todo", "Find and shortlist", f"{len(jobs)} jobs" if has_jobs else "Run search"),
        ("now" if has_jobs else "todo", "Referrals", "Find people" if not has_contacts else "Ready to message"),
        ("todo", "Message and apply", "You send them"),
    ]
    step_html = "".join(
        f'<div class="step {state}"><div class="dot">{"✓" if state == "done" else str(i + 1)}</div>'
        f'<b>{esc(name)}</b><small>{esc(note)}</small><br>'
        f'<span class="pill {"ok" if state == "done" else ("now" if state == "now" else "todo")}">'
        f'{"Done" if state == "done" else ("You are here" if state == "now" else "Next")}</span></div>'
        for i, (state, name, note) in enumerate(steps)
    )
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    page = (
        '<!DOCTYPE html><html lang="en"><head><meta charset="UTF-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        '<title>Job Search Pilot</title>'
        f'<style>{DASHBOARD_CSS}</style></head><body><div class="wrap">'
        '<h1>Your job search</h1>'
        f'<p class="sub">Jobs ranked by how well they match your resume. Updated {stamp}. Nothing is sent for you.</p>'
        f'<div class="steps">{step_html}</div>'
        f'<div class="grid">{"".join(cards) or "<p class=empty>No jobs yet. Run the search first.</p>"}</div>'
        '<p class="foot">Copy a message, check it, and send it yourself. Each job has its own resume to copy.</p>'
        f'</div><script>{DASHBOARD_JS}</script></body></html>'
    )
    out = HOME / "dashboard.html"
    out.write_text(page, encoding="utf-8")
    return out


def cmd_dashboard(_args) -> None:
    out = build_dashboard()
    print(f"Dashboard written: {out}")
    if os.name == "nt":
        os.startfile(out)  # type: ignore[attr-defined]


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="pilot.py", description=__doc__.split("\n")[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("init", help="create your config file").set_defaults(fn=cmd_init)
    sub.add_parser("search", help="find and rank new jobs").set_defaults(fn=cmd_search)
    sub.add_parser("board", help="write and open the job board page").set_defaults(fn=cmd_board)
    pp = sub.add_parser("people", help="find recruiters or hiring managers at a company")
    pp.add_argument("company")
    pp.add_argument("--limit", type=int, default=3)
    pp.set_defaults(fn=cmd_people)
    sub.add_parser("dashboard", help="build your job dashboard: scored jobs, referrals, messages and resumes").set_defaults(fn=cmd_dashboard)
    ppk = sub.add_parser("packet", help="HTML page for one job: resume summary, messages, LinkedIn search links")
    ppk.add_argument("company")
    ppk.add_argument("title", help="the job title as posted")
    ppk.add_argument("--description", default="", help="paste the job text, to match your skills")
    ppk.set_defaults(fn=cmd_packet)
    prp = sub.add_parser("report", help="build an HTML page of referrers and recruiters for a company")
    prp.add_argument("company")
    prp.set_defaults(fn=cmd_report)
    pr = sub.add_parser("recruiters", help="find 1-2 talent acquisition contacts at a company, with work emails")
    pr.add_argument("company")
    pr.add_argument("--domain", default="", help="the company's email domain, e.g. rangegroup.com")
    pr.add_argument("--limit", type=int, default=4, help="how many people to search (cost control)")
    pr.add_argument("--max-contacts", type=int, default=2, help="how many contacts to keep")
    pr.set_defaults(fn=cmd_recruiters)
    prf = sub.add_parser("referrers", help="find people at a company who share your school or past employer")
    prf.add_argument("company")
    prf.add_argument("--limit", type=int, default=3)
    prf.set_defaults(fn=cmd_referrers)
    pm = sub.add_parser("message", help="write a referral note and email from your settings (nothing is sent)")
    pm.add_argument("company")
    pm.add_argument("role")
    pm.add_argument("--contact", default="", help="the person's name, if you have one")
    pm.add_argument("--via", default="", help="shared school or past company to mention")
    pm.set_defaults(fn=cmd_message)
    pe = sub.add_parser("email", help="look up work emails on a company domain")
    pe.add_argument("domain", help="e.g. example.com")
    pe.add_argument("name", nargs="+", help="full names in quotes")
    pe.set_defaults(fn=cmd_email)
    return p


def main(argv=None) -> None:
    args = build_parser().parse_args(argv)
    args.fn(args)


if __name__ == "__main__":
    main()

