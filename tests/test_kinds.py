import os
import sys
import unittest
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "plugins", "agent-retro", "scripts"))
import retro  # noqa: E402


class ClassifyErrorTest(unittest.TestCase):
    def check(self, body, kind, detail=None):
        self.assertEqual(retro.classify_error(body), (kind, detail), body)

    def test_shell_quoting(self):
        self.check("Exit code 2\n/usr/bin/bash: -c: line 63: unexpected EOF while looking for matching `''", "shell_quoting")
        self.check("Exit code 1\nYou must provide a value expression following the '+' operator.\n"
                   "+ CategoryInfo : ParserError", "shell_quoting")

    def test_missing_dependency_names_the_tool(self):
        self.check("Exit code 127\n/usr/bin/bash: line 1: node: command not found", "missing_dependency", "node")
        self.check("claude : The term 'claude' is not recognized as the name of a cmdlet, function", "missing_dependency", "claude")
        self.check("pdftoppm is not installed. Install poppler-utils", "missing_dependency", "pdftoppm")
        self.check("Traceback (most recent call last):\n  File \"<string>\", line 2\nModuleNotFoundError: No module named 'PIL'",
                   "missing_dependency", "PIL")
        self.check("which: no uv.exe in (/usr/bin:/bin)", "missing_dependency", "uv")

    def test_edit_mismatch(self):
        self.check("<tool_use_error>File has been modified since read, either by the user or by a linter.", "edit_mismatch")
        self.check("<tool_use_error>String to replace not found in file.\nString: foo</tool_use_error>", "edit_mismatch")

    def test_blocked_site_names_the_domain(self):
        self.check("API Error: 400 The following domains are not accessible to our user agent: ['reddit.com'].",
                   "blocked_site", "reddit.com")

    def test_path_not_found(self):
        self.check("Exit code 2\nls: cannot access 'C:/x/shot.png': No such file or directory", "path_not_found")
        self.check("Get-ChildItem : Cannot find path 'C:\\x' because it does not exist.", "path_not_found")

    def test_python_error_names_the_exception(self):
        self.check("Exit code 1\nTraceback (most recent call last):\n  File \"<string>\", line 1, in <module>\n"
                   "json.decoder.JSONDecodeError: Expecting value", "python_error", "JSONDecodeError")
        self.check("Exit code 1\n  File \"C:\\tmp\\patch.py\", line 6\n    x = (\nSyntaxError: '(' was never closed",
                   "python_error", "SyntaxError")

    def test_blocked_command_and_bad_arguments(self):
        self.check("<tool_use_error>Blocked: sleep 45 followed by: gh pr checks", "blocked_command")
        self.check("Exit code 1\naccepts 1 arg(s), received 3", "bad_arguments")

    def test_unknown_is_other(self):
        self.check("Exit code 1", "other")


def session_with(kinds, details=None):
    d = defaultdict(Counter)
    for k, c in (details or {}).items():
        d[k].update(c)
    return {"error_kind_counts": Counter(kinds), "error_kind_details": d,
            "corrections": 0, "interrupts": 0, "permission_denials": 0, "retry_loops": 0, "correction_snippets": []}


class KindFindingsTest(unittest.TestCase):
    def test_one_finding_per_recurring_kind_with_details(self):
        a = session_with({"missing_dependency": 3, "shell_quoting": 1}, {"missing_dependency": {"node": 2, "uv": 1}})
        b = session_with({"missing_dependency": 1, "shell_quoting": 1}, {"missing_dependency": {"node": 1}})
        f = retro.kind_findings([a, b])
        self.assertEqual([x["kind"] for x in f], ["missing_dependency", "shell_quoting"])
        self.assertIn("4 times in 2 sessions", f[0]["issue"])
        self.assertIn("node ×3", f[0]["issue"])
        self.assertIn("(node, uv)", f[0]["fix"])
        self.assertNotIn("×", f[0]["fix"])

    def test_one_off_kinds_and_small_other_are_skipped(self):
        f = retro.kind_findings([session_with({"bad_arguments": 1, "other": 4})])
        self.assertEqual(f, [])

    def test_findings_rank_user_friction_first(self):
        s = session_with({"python_error": 5})
        s["corrections"] = 2
        f = retro.findings([s])
        self.assertEqual(f[0]["kind"], "corrections")
        self.assertEqual(f[1]["kind"], "python_error")

    def test_fixture_session_gets_kinds(self):
        s = retro.analyze_session(os.path.join(HERE, "fixtures", "sample-session.jsonl"))
        self.assertEqual(s["error_kind_counts"]["other"], 2)   # "Exit code 1 FAILED test_x" twice


if __name__ == "__main__":
    unittest.main()
