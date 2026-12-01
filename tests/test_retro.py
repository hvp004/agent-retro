import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "plugins", "agent-retro", "scripts"))
import retro  # noqa: E402

FIXTURE = os.path.join(HERE, "fixtures", "sample-session.jsonl")


class AnalyzeSessionTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.s = retro.analyze_session(FIXTURE)

    def test_counts_prompts_and_title(self):
        self.assertEqual(self.s["title"], "Fixture session")
        self.assertEqual(self.s["prompts"], 2)
        self.assertEqual(self.s["first_prompt"], "Add a health check endpoint")

    def test_friction_signals(self):
        self.assertEqual(self.s["interrupts"], 1)
        self.assertEqual(self.s["corrections"], 1)
        self.assertEqual(self.s["permission_denials"], 1)
        self.assertEqual(self.s["user_rejections"], 1)

    def test_tool_errors_and_retry_loop(self):
        self.assertEqual(self.s["tool_calls"], 5)
        self.assertEqual(self.s["tool_errors"], 4)
        self.assertEqual(self.s["failed_commands"], 2)
        self.assertEqual(self.s["retry_loops"], 1)  # identical pytest call failed twice in a row
        self.assertEqual(self.s["tool_error_by_tool"]["Bash"], 3)

    def test_tokens_deduped_by_message_id(self):
        self.assertEqual(self.s["output_tokens"], 5 * 50)
        self.assertEqual(self.s["input_tokens"], 5 * 110)
        self.assertEqual(self.s["cost_usd"], 0.5)

    def test_score_in_range_and_penalised(self):
        self.assertTrue(0 <= self.s["score"] < 100)

    def test_project_dir_name(self):
        self.assertEqual(retro.project_dir_name(r"C:\Users\me\repo"), "C--Users-me-repo")
        self.assertEqual(retro.project_dir_name("/home/me/my.repo"), "-home-me-my-repo")

    @unittest.skipUnless(os.name == "nt", "Windows path conversion")
    def test_msys_path_on_windows(self):
        self.assertEqual(retro.native_path("/c/Users/me/repo"), r"C:\Users\me\repo")
        self.assertEqual(retro.project_dir_name("/c/Users/me/repo"), "C--Users-me-repo")

    def test_report_and_markdown(self):
        rep = retro.report([self.s])
        self.assertEqual(rep["session_count"], 1)
        self.assertTrue(rep["findings"])
        self.assertIn("Fixture session", retro.markdown(rep))


if __name__ == "__main__":
    unittest.main()
