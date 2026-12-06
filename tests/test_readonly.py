"""Retro keeps working when it can't write its own files: a read-only home folder or Claude Code's sandbox.
A "read-only" folder is simulated portably by putting a file where the folder should be."""
import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "plugins", "agent-retro", "scripts"))
import retro  # noqa: E402


def run(*args):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = retro.main(list(args))
    return code, out.getvalue()


class ReadOnlyTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.root = os.path.join(self.tmp, "projects", "demo")
        os.makedirs(self.root)
        shutil.copy(os.path.join(HERE, "fixtures", "sample-session.jsonl"), self.root)
        blocker = os.path.join(self.tmp, "not-a-folder")
        open(blocker, "w").close()
        self.unwritable = os.path.join(blocker, "history.jsonl")   # its "folder" is a file
        self.base = ["--root", os.path.join(self.tmp, "projects"), "--all-projects", "--days", "36500",
                     "--history-file", self.unwritable, "--cwd", self.tmp]

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_report_completes_with_a_note(self):
        code, out = run(*self.base, "--format", "brief")
        self.assertEqual(code, 0)
        b = json.loads(out)
        self.assertEqual(b["session_count"], 1)
        self.assertIn("couldn't be saved", b["history_note"])

    def test_markdown_mentions_it(self):
        code, out = run(*self.base)
        self.assertEqual(code, 0)
        self.assertIn("Note: History couldn't be saved", out)

    def test_no_note_when_history_saves(self):
        ok = self.base[:-4] + ["--history-file", os.path.join(self.tmp, "h", "history.jsonl"), "--cwd", self.tmp]
        code, out = run(*ok, "--format", "brief")
        self.assertEqual(code, 0)
        self.assertNotIn("history_note", json.loads(out))
        self.assertTrue(os.path.exists(os.path.join(self.tmp, "h", "history.jsonl")))
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "h", "history.jsonl.tmp")))

    def test_merge_history_keeps_this_run_in_memory(self):
        s = retro.analyze_session(os.path.join(self.root, "sample-session.jsonl"))
        hist = retro.merge_history(self.unwritable, [s], None)
        self.assertEqual(len(hist), 1)

    def test_proposals_print_with_a_note(self):
        code, out = run(*self.base, "--proposals")
        self.assertEqual(code, 0)
        p = json.loads(out)
        self.assertIn("proposals", p)
        self.assertIn("--text", p["note"])

    def test_write_rules_with_text_needs_no_saved_list(self):
        code, out = run(*self.base, "--write-rules", "project", "--text", "Use the csv module, not pandas.")
        self.assertEqual(code, 0)
        with open(os.path.join(self.tmp, "CLAUDE.md"), encoding="utf-8") as f:
            self.assertIn("Use the csv module, not pandas.", f.read())

    def test_write_rules_with_id_still_needs_the_list(self):
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            code, _ = run(*self.base, "--write-rules", "project", "--id", "1")
        self.assertEqual(code, 1)
        self.assertIn("--proposals first", err.getvalue())
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "CLAUDE.md")))


if __name__ == "__main__":
    unittest.main()
