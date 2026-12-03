import json
from collections import Counter
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "plugins", "agent-retro", "scripts"))
import retro  # noqa: E402

FIXTURE = os.path.join(HERE, "fixtures", "sample-session.jsonl")


def many_sessions(n=14):
    base = retro.analyze_session(FIXTURE)
    out = []
    for i in range(n):
        s = dict(base)
        s["session_id"] = f"s{i:02d}"
        s["title"] = f"Session {i} " + "x" * 80
        s["score"] = 100 if i >= 11 else 50 + i
        s["error_samples"] = Counter({f"Bash: long error text number {j}": 1 for j in range(30)})   # bulk brief must drop
        out.append(s)
    return out


class BriefTest(unittest.TestCase):
    def setUp(self):
        self.rep = json.loads(json.dumps(retro.report(many_sessions(), None), default=str))
        self.b = retro.brief(self.rep)

    def test_keeps_what_the_write_up_needs(self):
        for k in ("scope", "overall_score", "session_count", "sessions", "sessions_not_shown", "totals", "findings"):
            self.assertIn(k, self.b)
        s = self.b["sessions"][0]
        self.assertEqual(set(s) - {"partial"}, {"title", "score", "score_reasons", "prompts", "cost_usd"})

    def test_lowest_ten_and_counts_of_the_rest(self):
        self.assertEqual([s["score"] for s in self.b["sessions"]], list(range(50, 60)))
        self.assertEqual(self.b["sessions_not_shown"], {"below_100": 1, "clean_100": 3})

    def test_titles_trimmed_and_bulk_dropped(self):
        self.assertTrue(all(len(s["title"]) <= 60 for s in self.b["sessions"]))
        text = json.dumps(self.b)
        self.assertNotIn("error_samples", text)
        self.assertNotIn("long error text", text)

    def test_much_smaller_than_full_report(self):
        full = len(json.dumps(self.rep))
        small = len(json.dumps(self.b, separators=(",", ":")))
        self.assertLess(small, full / 5)

    def test_optional_parts_only_when_present(self):
        self.assertNotIn("rules_effect", self.b)
        self.assertNotIn("html_report", self.b)
        rep = dict(self.rep, html_report="/tmp/r.html",
                   rules_effect=[{"date": "2026-01-01", "kind": "python_error", "line": "Run Python from a file.",
                                  "before": {"per_session": 1.2, "sessions": 9},
                                  "after": {"per_session": 0.3, "sessions": 4}, "verdict": "fewer"}])
        b = retro.brief(rep)
        self.assertEqual(b["html_report"], "/tmp/r.html")
        self.assertEqual(b["rules_effect"][0]["before"], 1.2)
        self.assertEqual(b["rules_effect"][0]["sessions_after"], 4)


if __name__ == "__main__":
    unittest.main()
