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


class Messages(unittest.TestCase):
    me = {"name": "Ana Lee", "title": "QA Lead", "years": 14, "school": "Uni A",
          "highlights": ["Cut regression effort 80%"]}

    def test_note_uses_only_settings_facts(self):
        m = pilot.build_messages(self.me, "Acme", "QA Lead", "Sam Roe", "Uni A")
        self.assertIn("Hi Sam", m["referral_note"])
        self.assertIn("14 years", m["referral_note"])
        self.assertIn("Cut regression effort 80%", m["referral_note"])
        self.assertIn("Uni A", m["referral_note"])
        self.assertTrue(m["email"].startswith("Subject: QA Lead at Acme"))

    def test_safe_name(self):
        self.assertEqual(pilot.safe_name("Dye & Durham Corp."), "dye-durham-corp")


class Referrers(unittest.TestCase):
    def test_dedupes_people_across_school_and_past_company(self):
        calls = []
        def fake(provider, endpoint, body):
            calls.append(body["q"])
            return {"output": {"people": [{"name": "Kim Doe", "title": "QA"}]}, "cost": 0.01}
        with tempfile.TemporaryDirectory() as tmp, \
             mock.patch.dict(os.environ, {"PILOT_HOME": tmp}), \
             mock.patch.object(pilot, "HOME", Path(tmp)), \
             mock.patch.object(pilot, "monid_balance", return_value=1.0), \
             mock.patch.object(pilot, "monid_run", side_effect=fake):
            (Path(tmp) / "config.json").write_text(json.dumps({
                "roles": ["QA Lead"], "locations": ["Toronto"], "skills": [],
                "me": {"school": "Uni A", "past_companies": ["Old Co"]}}), encoding="utf-8")
            pilot.cmd_referrers(type("A", (), {"company": "Acme", "limit": 3})())
        self.assertEqual(len(calls), 2)
        self.assertIn("studied at Uni A", calls[0])
        self.assertIn("previously worked at Old Co", calls[1])


class CompanyMatch(unittest.TestCase):
    def test_exact_company_only(self):
        self.assertTrue(pilot.same_company("Range", "Range"))
        self.assertTrue(pilot.same_company("Range, Inc.", "range"))
        self.assertFalse(pilot.same_company("Range Tax Advisors, LLC", "Range"))
        self.assertFalse(pilot.same_company("Wise", "Range"))

    def test_referrers_drops_people_at_other_companies(self):
        def fake(provider, endpoint, body):
            return {"output": {"people": [
                {"name": "Meg Rose", "company": "Range"},
                {"name": "Connor Dempsey", "company": "Range Tax Advisors, LLC"},
                {"name": "Tim Wise", "company": "Wise"},
            ]}, "cost": 0.01}
        with tempfile.TemporaryDirectory() as tmp, \
             mock.patch.object(pilot, "HOME", Path(tmp)), \
             mock.patch.object(pilot, "monid_balance", return_value=1.0), \
             mock.patch.object(pilot, "monid_run", side_effect=fake):
            (Path(tmp) / "config.json").write_text(json.dumps({
                "roles": ["QA Lead"], "locations": ["Toronto"], "skills": [],
                "me": {"past_companies": ["Old Co"]}}), encoding="utf-8")
            pilot.cmd_referrers(type("A", (), {"company": "Range", "limit": 3})())
            saved = json.loads((Path(tmp) / "referrers" / "range.json").read_text(encoding="utf-8"))
        self.assertEqual([p["name"] for p in saved], ["Meg Rose"])


class Recruiters(unittest.TestCase):
    def test_keeps_only_company_people_and_adds_verified_email(self):
        calls = []
        def fake(provider, endpoint, body):
            calls.append(endpoint)
            if endpoint == "/enrich/people":
                return {"output": {"people": [
                    {"name": "Emily Heughan", "company": "Range"},
                    {"name": "Other Person", "company": "TEKsystems"},
                    {"name": "Kevin Calderon", "company": "Range"},
                    {"name": "Third Person", "company": "Range"},
                ]}, "cost": 0.2}
            return {"output": {"results": [
                {"status": "enriched", "value": "emily@rangegroup.com", "verified": True},
                {"status": "enriched", "value": "kevin@rangegroup.com", "verified": True},
            ]}, "cost": 0.1}
        with tempfile.TemporaryDirectory() as tmp, \
             mock.patch.object(pilot, "HOME", Path(tmp)), \
             mock.patch.object(pilot, "monid_balance", return_value=1.0), \
             mock.patch.object(pilot, "monid_run", side_effect=fake):
            pilot.cmd_recruiters(type("A", (), {"company": "Range", "domain": "rangegroup.com",
                                                "limit": 4, "max_contacts": 2})())
            saved = json.loads((Path(tmp) / "recruiters" / "range.json").read_text(encoding="utf-8"))
        self.assertEqual([p["name"] for p in saved], ["Emily Heughan", "Kevin Calderon"])
        self.assertTrue(all(p["email_verified"] for p in saved))
        self.assertEqual(calls, ["/enrich/people", "/enrich/email"])


class SpendCap(unittest.TestCase):
    def test_stops_before_a_call_that_could_pass_the_limit(self):
        calls = []
        def fake(provider, endpoint, body):
            calls.append(body)
            return {"output": {"people": []}, "cost": 0.30}
        with tempfile.TemporaryDirectory() as tmp, \
             mock.patch.object(pilot, "HOME", Path(tmp)), \
             mock.patch.object(pilot, "monid_balance", return_value=1.0), \
             mock.patch.object(pilot, "monid_run", side_effect=fake):
            (Path(tmp) / "config.json").write_text(json.dumps({
                "roles": ["QA Lead"], "locations": ["Toronto"], "skills": [],
                "me": {"school": "Uni A", "past_companies": ["Old Co", "Other Co"]}}), encoding="utf-8")
            pilot.cmd_referrers(type("A", (), {"company": "Acme", "limit": 3})())
        self.assertEqual(len(calls), 1)  # second call would push past $0.50


if __name__ == "__main__":
    unittest.main()
