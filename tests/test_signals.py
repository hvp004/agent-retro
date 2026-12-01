import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "plugins", "agent-retro", "scripts"))
import retro  # noqa: E402

N = [0]


def call(name, inp):
    N[0] += 1
    tid = f"t{N[0]}"
    return tid, {"type": "assistant", "message": {"id": f"m{N[0]}", "role": "assistant", "content": [
        {"type": "tool_use", "id": tid, "name": name, "input": inp}]}}


def result(tid, body, err=False):
    return {"type": "user", "message": {"role": "user", "content": [
        {"type": "tool_result", "tool_use_id": tid, "content": body, "is_error": err}]}}


def run(*steps):
    """steps: (tool name, input, output, is_error). Returns the analyzed session."""
    lines = [{"type": "user", "message": {"role": "user", "content": "fix the bug"}}]
    for name, inp, out, err in steps:
        tid, c = call(name, inp)
        lines += [c, result(tid, out, err)]
    fd, path = tempfile.mkstemp(suffix=".jsonl")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write("\n".join(json.dumps(x) for x in lines) + "\n")
    try:
        return retro.analyze_session(path)
    finally:
        os.remove(path)


EDIT = lambda old, new: ("Edit", {"file_path": "a.py", "old_string": old, "new_string": new}, "ok", False)
BASH = lambda cmd, out, err=False: ("Bash", {"command": cmd}, out, err)
UNIT_FAIL = "Ran 3 tests in 0.01s\n\nFAILED (failures=1)"
UNIT_OK = "Ran 3 tests in 0.01s\n\nOK"


class UndoneEditTest(unittest.TestCase):
    def test_exact_reversal_counts(self):
        s = run(EDIT("x = 1", "x = 2"), EDIT("y", "z"), EDIT("x = 2", "x = 1"))
        self.assertEqual(s["reverted_edits"], 1)

    def test_further_change_is_not_an_undo(self):
        s = run(EDIT("x = 1", "x = 2"), EDIT("x = 2", "x = 3"))
        self.assertEqual(s["reverted_edits"], 0)

    def test_git_restore_counts(self):
        s = run(BASH("git restore src/a.py", ""), BASH("git checkout -- b.py", ""),
                BASH("git restore --staged c.py", ""), BASH("git checkout main", ""))
        self.assertEqual(s["reverted_edits"], 2)


class TestRunTest(unittest.TestCase):
    def test_red_to_green(self):
        s = run(BASH("python -m unittest discover -s tests", UNIT_FAIL, True),
                BASH("python -m unittest discover -s tests 2>&1 | tail -3", UNIT_OK))
        self.assertEqual((s["test_runs"], s["test_runs_failed"], s["red_to_green"], s["tests_left_failing"]),
                         (2, 1, 1, 0))

    def test_failing_test_run_is_not_a_tool_error(self):
        s = run(BASH("pytest -q", "2 failed, 5 passed in 0.3s", True))
        self.assertEqual(s["tool_errors"], 0)
        self.assertEqual(s["tests_left_failing"], 1)
        _, parts = retro.score_parts(s)
        self.assertIn("tests_left_failing", parts)

    def test_failure_hidden_by_tail_is_still_seen(self):
        s = run(BASH("python -m unittest 2>&1 | tail -1", "FAILED (errors=1)"))
        self.assertEqual(s["test_runs_failed"], 1)

    def test_code_that_mentions_a_runner_is_not_a_run(self):
        s = run(BASH("cat > t.py <<'EOF'\nimport unittest\nclass T(unittest.TestCase): pass\nEOF", ""),
                BASH("grep -n pytest README.md", "3: pytest"))
        self.assertEqual(s["test_runs"], 0)

    def test_last_verdict_in_mixed_output_wins(self):
        self.assertEqual(retro.test_verdict("line: FAILED (\nRan 4 tests\n\nOK"), "pass")
        self.assertEqual(retro.test_verdict("5 passed\nthen\nFAILED (failures=2)"), "fail")
        self.assertIsNone(retro.test_verdict("no test output here"))

    def test_runners(self):
        for cmd in ("pytest", "cd x && python3 -I -m pytest -q", "npm test", "npm run test", "npx jest",
                    "uv run pytest", "go test ./...", "cargo test"):
            self.assertTrue(retro.TEST_CMD_RE.search(cmd), cmd)


class FindingsTest(unittest.TestCase):
    def test_findings_for_undone_edits_and_failing_tests(self):
        a = run(EDIT("a", "b"), EDIT("b", "a"), EDIT("c", "d"), EDIT("d", "c"),
                BASH("pytest", "1 failed in 0.1s", True))
        kinds = [f["kind"] for f in retro.findings([a])]
        self.assertIn("reverted_edits", kinds)
        self.assertIn("tests_left_failing", kinds)

    def test_markdown_reports_test_progress(self):
        s = run(BASH("pytest", "1 failed", True), BASH("pytest", "3 passed"))
        s["title"] = "x"
        md = retro.markdown(retro.report([s]))
        self.assertIn("1 failing → passing", md)


if __name__ == "__main__":
    unittest.main()
