import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stdout, redirect_stderr

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "plugins", "agent-retro", "scripts"))
import retro  # noqa: E402


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def finding(kind, issue="x", details=None, examples=None):
    f = {"kind": kind, "issue": issue, "count": 1, "fix": "f"}
    if details is not None:
        f["details"] = details
    if examples:
        f["examples"] = examples
    f["rule"] = retro.rule_for(f)
    return f


class RuleTest(unittest.TestCase):
    def test_rules_name_details_and_have_no_quotes_or_backticks(self):
        r = retro.rule_for({"kind": "missing_dependency", "details": {"node": 4, "jq": 1}})
        self.assertIn("node, jq", r)
        for kind in retro.RULES:
            line = retro.rule_for({"kind": kind, "details": {"x": 1}})
            self.assertNotRegex(line, r"[`\"]", kind)

    def test_no_rule_without_details_or_for_unknown_kinds(self):
        self.assertIsNone(retro.rule_for({"kind": "blocked_site", "details": {}}))
        self.assertIsNone(retro.rule_for({"kind": "corrections"}))
        self.assertIsNone(retro.rule_for({"kind": "other"}))


class ProposalTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.dir)

    def test_numbering_manual_review_and_already_present(self):
        with open(os.path.join(self.dir, "CLAUDE.md"), "w", encoding="utf-8") as f:
            f.write("# Notes\n\n- " + retro.RULES["shell_quoting"] + "\n")
        rep = {"findings": [
            finding("corrections", examples=["no, use the other file"]),
            finding("permission_denials"),
            finding("shell_quoting"),
            finding("other"),
            finding("python_error"),
        ]}
        props = retro.proposals(rep, self.dir)
        self.assertEqual([(p["id"], p["kind"]) for p in props["proposals"]],
                         [(1, "corrections"), (2, "shell_quoting"), (3, "python_error")])
        self.assertTrue(props["proposals"][0]["needs_wording"])
        self.assertEqual(props["proposals"][1]["already_in"], ["project"])
        self.assertEqual(len(props["manual_review"]), 1)
        self.assertEqual(props["targets"]["project"], os.path.join(self.dir, "CLAUDE.md"))


class WriteRulesTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.path = os.path.join(self.dir, "CLAUDE.md")

    def tearDown(self):
        shutil.rmtree(self.dir)

    def test_appends_under_heading_keeping_existing_text(self):
        with open(self.path, "w", encoding="utf-8") as f:
            f.write("# Project\n\nUse uv.\n")
        r = retro.write_rules(self.path, ["Line one.", "Line two."])
        text = read(self.path)
        self.assertTrue(text.startswith("# Project\n\nUse uv.\n\n## From agent-retro ("))
        self.assertIn("\n\n- Line one.\n- Line two.\n", text)
        self.assertNotIn("\n\n\n", text)
        self.assertEqual(r["added"], ["Line one.", "Line two."])
        self.assertIn("+- Line one.", r["diff"])

    def test_creates_missing_file_and_skips_duplicates(self):
        retro.write_rules(self.path, ["Same line."])
        r = retro.write_rules(self.path, ["same   LINE.", "New line."])
        self.assertEqual(r["skipped_already_there"], ["same LINE."])
        self.assertEqual(r["added"], ["New line."])
        self.assertEqual(read(self.path).count("Same line."), 1)

    def test_nothing_new_leaves_file_untouched(self):
        retro.write_rules(self.path, ["Only line."])
        before = read(self.path)
        r = retro.write_rules(self.path, ["Only line."])
        self.assertEqual(r["added"], [])
        self.assertEqual(r["diff"], "")
        self.assertEqual(read(self.path), before)


class CliTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.proj = os.path.join(self.dir, "proj")
        os.makedirs(self.proj)
        self.hist = os.path.join(self.dir, "state", "history.jsonl")
        os.makedirs(os.path.dirname(self.hist))
        snap = {"targets": {"project": os.path.join(self.proj, "CLAUDE.md"), "user": os.path.join(self.dir, "u.md")},
                "proposals": [{"id": 1, "line": "Rule one."}, {"id": 2, "line": None}], "manual_review": []}
        with open(os.path.join(self.dir, "state", "proposals.json"), "w", encoding="utf-8") as f:
            json.dump(snap, f)

    def tearDown(self):
        shutil.rmtree(self.dir)

    def run_cli(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = retro.main(["--history-file", self.hist, *args])
        return code, out.getvalue(), err.getvalue()

    def test_write_by_number_and_text(self):
        code, out, _ = self.run_cli("--write-rules", "project", "--id", "1", "--text", "My own rule.")
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["added"], ["Rule one.", "My own rule."])
        self.assertIn("- My own rule.", read(os.path.join(self.proj, "CLAUDE.md")))

    def test_user_target(self):
        self.run_cli("--write-rules", "user", "--id", "1")
        self.assertTrue(os.path.exists(os.path.join(self.dir, "u.md")))
        self.assertFalse(os.path.exists(os.path.join(self.proj, "CLAUDE.md")))

    def test_rejects_unknown_or_unworded_numbers(self):
        for i in ("2", "9"):
            code, _, err = self.run_cli("--write-rules", "project", "--id", i)
            self.assertEqual(code, 1)
            self.assertIn("Unknown proposal", err)
        self.assertFalse(os.path.exists(os.path.join(self.proj, "CLAUDE.md")))


if __name__ == "__main__":
    unittest.main()
