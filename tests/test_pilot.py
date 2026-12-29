import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import pilot  # noqa: E402


class Scoring(unittest.TestCase):
    cfg = {"skills": ["Python", "Playwright", "SQL"], "exclude_words": ["intern"]}

    def test_counts_skill_matches_in_title_and_description(self):
        job = {"title": "QA Lead", "description": "Python and Playwright required"}
        score, hits = pilot.score_job(job, self.cfg)
        self.assertEqual(score, 2)
        self.assertEqual(hits, ["Python", "Playwright"])

    def test_excludes_by_word(self):
        self.assertIsNotNone(pilot.excluded({"title": "QA Intern", "company": "X"}, self.cfg))
        self.assertIsNone(pilot.excluded({"title": "QA Lead", "company": "X"}, self.cfg))


class Search(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name)
        (self.home / "config.json").write_text(json.dumps({
            "roles": ["QA Lead"], "locations": ["Toronto, Ontario"],
            "skills": ["Python", "Playwright"], "exclude_words": ["intern"],
            "shortlist_size": 5,
        }), encoding="utf-8")
        self.env = mock.patch.dict(os.environ, {"PILOT_HOME": str(self.home)})
        self.env.start()
        pilot.HOME = self.home

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()

    def test_search_ranks_dedupes_and_skips_seen(self):
        rows = [
            {"job_id": "1", "title": "QA Lead", "company": "Acme", "url": "u1", "description": "Python Playwright"},
            {"job_id": "2", "title": "QA Intern", "company": "Beta", "url": "u2", "description": "Python"},
            {"job_id": "3", "title": "QA Lead", "company": "Gamma", "url": "u3", "description": "none"},
        ]
        fake = {"output": {"rows": rows}, "cost": 0.0001}
        with mock.patch.object(pilot, "monid_balance", return_value=1.0), \
             mock.patch.object(pilot, "monid_run", return_value=fake):
            pilot.cmd_search(None)
        top = json.loads((self.home / "last_search.json").read_text(encoding="utf-8"))
        self.assertEqual([j["job_id"] for j in top], ["1", "3"])  # intern dropped, best first
        self.assertEqual(top[0]["_score"], 2)
        seen = json.loads((self.home / "seen.json").read_text(encoding="utf-8"))
        self.assertEqual(sorted(seen), ["1", "2", "3"])

    def test_refuses_to_run_with_low_balance(self):
        with mock.patch.object(pilot, "monid_balance", return_value=0.0):
            with self.assertRaises(SystemExit):
                pilot.cmd_search(None)


if __name__ == "__main__":
    unittest.main()
