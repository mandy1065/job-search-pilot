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
