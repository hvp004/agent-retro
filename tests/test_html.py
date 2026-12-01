import io
import json
import os
import re
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stdout

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "plugins", "agent-retro", "scripts"))
import retro  # noqa: E402
import report_html  # noqa: E402

FIXTURE = os.path.join(HERE, "fixtures", "sample-session.jsonl")


def sample_report(**over):
    s = retro.analyze_session(FIXTURE)
    rep = retro.report([s], None, hist={}, history_path="h.jsonl")
    rep["history"]["weekly"] = [{"week": "2026-01-05", "sessions": 3, "avg_score": 70},
                                {"week": "2026-01-12", "sessions": 4, "avg_score": 78}]
    rep = json.loads(json.dumps(rep, default=str))
    rep.update(over)
    return rep


class RenderTest(unittest.TestCase):
    def test_sections_and_dark_default(self):
        page = report_html.render(sample_report(), retro.KIND_LABELS)
        self.assertIn('<html lang="en" data-theme="dark">', page)
        for heading in ("Weekly average score", "Lowest-scoring sessions", "Findings", "Tool errors by kind"):
            self.assertIn(heading, page)
        self.assertIn("Fixture session", page)
        self.assertIn("+8", page)                      # change vs the week before
        self.assertIn('class="copy"', page)

    def test_loads_nothing_from_the_network(self):
        page = report_html.render(sample_report(), retro.KIND_LABELS)
        self.assertIsNone(re.search(r"(src|href)\s*=\s*[\"']?https?:", page))
        self.assertNotIn("@import", page)
        self.assertNotIn("<link", page)

    def test_text_from_logs_is_escaped(self):
        rep = sample_report()
        rep["sessions"][0]["title"] = '<script>alert("x")</script>'
        rep["findings"][0]["issue"] = "a < b & c"
        page = report_html.render(rep, retro.KIND_LABELS)
        self.assertNotIn('<script>alert("x")</script>', page)
        self.assertIn("&lt;script&gt;", page)
        self.assertIn("a &lt; b &amp; c", page)

    def test_empty_report(self):
        rep = retro.report([], None)
        page = report_html.render(json.loads(json.dumps(rep)), retro.KIND_LABELS)
        self.assertIn("Every session scored 100", page)
        self.assertIn("No tool errors in this period", page)
        self.assertIn("two or more weeks", page)

    def test_charts_have_accessible_labels(self):
        page = report_html.render(sample_report(), retro.KIND_LABELS)
        self.assertIn('aria-label="Weekly average score: week of 2026-01-05 70', page)
        self.assertIn('aria-label="Tool errors by kind:', page)


class CliTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        proj = os.path.join(self.dir, "projects", "p")
        os.makedirs(proj)
        shutil.copy(FIXTURE, os.path.join(proj, "aaaa.jsonl"))
        self.root = os.path.dirname(proj)

    def tearDown(self):
        shutil.rmtree(self.dir)

    def test_html_flag_writes_page_and_reports_path(self):
        out_path = os.path.join(self.dir, "out", "r.html")
        buf = io.StringIO()
        with redirect_stdout(buf):
            retro.main(["--root", self.root, "--all-projects", "--days", "36500", "--include-current",
                        "--no-history", "--format", "json", "--html", out_path])
        rep = json.loads(buf.getvalue())
        self.assertEqual(rep["html_report"], os.path.abspath(out_path))
        with open(out_path, encoding="utf-8") as f:
            self.assertIn("agent-retro", f.read())


if __name__ == "__main__":
    unittest.main()
