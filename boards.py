"""Company job boards (Greenhouse). Each board is a company's own careers page.

Settings: config.json -> "boards": {"greenhouse": ["range", "databricks"]}
Each board is searched for two title keywords, in parallel, and only Canada-based roles are kept.
"""
from __future__ import annotations

import html as html_lib
import re
from concurrent.futures import ThreadPoolExecutor

import pilot

TITLE_KEYWORDS = ["QA", "Quality"]
CANADA_WORDS = ("canada", "toronto", "hamilton", "ontario")


def to_plain_text(raw: str | None) -> str:
    """Greenhouse returns HTML with escaped tags. Turn it into readable text."""
    if not raw:
        return ""
    text = html_lib.unescape(raw)
    text = re.sub(r"(?i)<br\s*/?>|</p>|</li>|</h\d>", "\n", text)
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"[ \t]+", " ", text)
    return text.strip()


def canada_role(location: str) -> bool:
    text = (location or "").lower()
    return any(word in text for word in CANADA_WORDS)


def _one_search(board: str, word: str) -> tuple[list[dict], float]:
    try:
        res = pilot.monid_run(
            "litescrape", "/greenhouse/jobs",
            query={"board": board, "q": word, "limit": 50, "include_content": True},
        )
    except RuntimeError:
        return [], 0.0
    return res["output"].get("jobs", []), res["cost"]


def greenhouse_rows(cfg: dict, seen: set[str], budget_left: float) -> tuple[dict[str, dict], float]:
    """New Canada-based QA roles from the configured Greenhouse boards. Returns (jobs, dollars spent)."""
    boards = (cfg.get("boards") or {}).get("greenhouse", [])
    pairs = [(b, w) for b in boards for w in TITLE_KEYWORDS]
    if not pairs:
        return {}, 0.0

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(lambda p: _one_search(*p), pairs))

    jobs: dict[str, dict] = {}
    spent = 0.0
    for (board, _word), (rows, cost) in zip(pairs, results):
        spent += cost
        for row in rows:
            key = str(row.get("link") or row.get("id"))
            if key in seen or key in jobs or not canada_role(row.get("location", "")):
                continue
            jobs[key] = {
                "job_id": key,
                "title": (row.get("title") or "").strip(),
                "company": row.get("company_name") or board,
                "location": row.get("location") or "",
                "posted": (row.get("first_published") or "")[:10],
                "url": row.get("link") or "",
                "description": to_plain_text(row.get("content")),
                "source": "greenhouse",
            }
    return jobs, spent
