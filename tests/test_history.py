import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "plugins", "agent-retro", "scripts"))
import retro  # noqa: E402

FIXTURE = os.path.join(HERE, "fixtures", "sample-session.jsonl")
TEXT_FIELDS = ("title", "first_prompt", "correction_snippets", "error_samples", "error_keys", "error_kind_details",
               "project", "log_path")


def scored(session_id="s1", score=80, start="2026-01-05T10:00:00+00:00"):
    s = retro.analyze_session(FIXTURE)
    s["session_id"], s["score"] = session_id, score
    s["start"] = datetime.fromisoformat(start)
    return s


class HistoryTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.path = os.path.join(self.dir, "sub", "history.jsonl")

    def tearDown(self):
        shutil.rmtree(self.dir)

    def test_record_keeps_numbers_not_text(self):
        r = retro.history_record(scored(), None)
        for k in TEXT_FIELDS:
            self.assertNotIn(k, r)
        self.assertEqual(r["scope"], "*")
        self.assertEqual(r["counts"]["corrections"], 1)
        self.assertIn("other", r["error_kinds"])
        dumped = json.dumps(r)
        self.assertNotIn("FastAPI", dumped)               # the correction's text
        self.assertNotIn("Fixture session", dumped)       # the title
        self.assertNotIn("FAILED test_x", dumped)         # an error message

    def test_save_creates_folder_and_updates_in_place(self):
        retro.save_history(self.path, [scored("a", 70), scored("b", 90)], None)
        hist = retro.save_history(self.path, [scored("a", 75)], None)   # rescored
        self.assertEqual(len(hist), 2)
        with open(self.path, encoding="utf-8") as f:
            lines = [json.loads(x) for x in f]
        self.assertEqual({(r["session_id"], r["score"]) for r in lines}, {("a", 75), ("b", 90)})

    def test_scopes_are_kept_apart(self):
        retro.save_history(self.path, [scored("a", 70)], None)
        hist = retro.save_history(self.path, [scored("a", 50)], "/home/me/proj")
        self.assertEqual(len(hist), 2)
        self.assertEqual(hist[("a", "*")]["score"], 70)

    def test_sessions_outlive_their_logs(self):
        retro.save_history(self.path, [scored("old", 60, "2025-12-01T10:00:00+00:00")], None)
        hist = retro.save_history(self.path, [scored("new", 90)], None)  # "old" wasn't rescored this run
        self.assertIn(("old", "*"), hist)

    def test_weekly_trend(self):
        hist = retro.save_history(self.path, [
            scored("a", 60, "2026-01-05T10:00:00+00:00"),   # Monday
            scored("b", 80, "2026-01-11T23:00:00+00:00"),   # Sunday, same week
            scored("c", 90, "2026-01-12T09:00:00+00:00"),   # next Monday
        ], None)
        self.assertEqual(retro.weekly_trend(hist, None), [
            {"week": "2026-01-05", "sessions": 2, "avg_score": 70},
            {"week": "2026-01-12", "sessions": 1, "avg_score": 90},
        ])
        self.assertEqual(retro.weekly_trend(hist, "/elsewhere"), [])

    def test_corrupt_lines_are_skipped(self):
        os.makedirs(os.path.dirname(self.path))
        with open(self.path, "w", encoding="utf-8") as f:
            f.write("not json\n" + json.dumps(retro.history_record(scored("a"), None)) + "\n")
        self.assertEqual(list(retro.load_history(self.path)), [("a", "*")])


class CliTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.root = os.path.join(self.dir, "projects", "proj")
        os.makedirs(self.root)
        shutil.copy(FIXTURE, os.path.join(self.root, "aaaa.jsonl"))
        now = datetime.now(timezone.utc).timestamp()
        os.utime(os.path.join(self.root, "aaaa.jsonl"), (now, now))
        self.hist = os.path.join(self.dir, "history.jsonl")

    def tearDown(self):
        shutil.rmtree(self.dir)

    def run_cli(self, *args):
        out = io.StringIO()
        with redirect_stdout(out):
            code = retro.main(["--root", os.path.dirname(self.root), "--all-projects", "--days", "36500",
                               "--history-file", self.hist, "--include-current", "--format", "json", *args])
        return code, out.getvalue()

    def test_run_writes_history_and_reports_it(self):
        code, out = self.run_cli()
        self.assertEqual(code, 0)
        self.assertTrue(os.path.exists(self.hist))
        self.assertEqual(json.loads(out)["history"]["sessions_saved"], 1)

    def test_no_history_leaves_no_file(self):
        code, out = self.run_cli("--no-history")
        self.assertFalse(os.path.exists(self.hist))
        self.assertIsNone(json.loads(out)["history"])

    def test_forget_deletes_the_file(self):
        self.run_cli()
        code, out = self.run_cli("--forget")
        self.assertEqual(code, 0)
        self.assertFalse(os.path.exists(self.hist))
        self.assertIn("Deleted", out)


if __name__ == "__main__":
    unittest.main()
