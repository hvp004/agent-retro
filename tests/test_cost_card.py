import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "plugins", "agent-retro", "scripts"))
import retro  # noqa: E402
import report_html  # noqa: E402

W = {
    "by_kind": {
        "shell_quoting": {"events": 13, "extra_requests": 13, "output_tokens": 85712, "context_tokens": 1, "usd": 0.81},
        "python_error": {"events": 25, "extra_requests": 25, "output_tokens": 42982, "context_tokens": 1, "usd": 1.56},
        "corrections": {"events": 7, "extra_requests": 24, "output_tokens": 24131, "context_tokens": 1, "usd": 1.77},
        "other": {"events": 4, "extra_requests": 4, "output_tokens": 10172, "context_tokens": 1, "usd": 0.27},
        "path_not_found": {"events": 7, "extra_requests": 7, "output_tokens": 7057, "context_tokens": 1, "usd": 0.42},
        "blocked_site": {"events": 5, "extra_requests": 5, "output_tokens": 4910, "context_tokens": 1, "usd": 0.31},
        "bad_arguments": {"events": 2, "extra_requests": 2, "output_tokens": 1077, "context_tokens": 1, "usd": 0.12},
    },
    "total": {"events": 63, "extra_requests": 80, "output_tokens": 176041, "context_tokens": 7, "usd": 5.26},
    "share_pct": {"requests": 4.1, "output_tokens": 7.7, "context_tokens": 3.3},
    "all": {"requests": 2736, "output_tokens": 3049123, "context_tokens": 1},
}


class CostCardTest(unittest.TestCase):
    def setUp(self):
        self.html = report_html.cost_card(W, retro.KIND_LABELS, 23)

    def test_tiles(self):
        self.assertIn(">63<", self.html)                                    # recurring problems
        self.assertIn("93% sorted into a kind", self.html)                  # (56 - 4 other) / 56 tool errors
        self.assertIn("4.1<small>%</small>", self.html)
        self.assertIn("7.7<small>%</small>", self.html)
        self.assertIn("6.6<small>k</small>", self.html)                     # 85712 / 13, the costliest per incident
        self.assertIn("shell quoting or syntax broke, the costliest", self.html)
        self.assertIn("23 sessions · 2,736 requests", self.html)

    def test_bars_top_five_then_everything_else(self):
        self.assertEqual(self.html.count('class="brow"'), 6)
        self.assertIn("Everything else", self.html)
        self.assertEqual(self.html.count('class="b top"'), 1)               # only the biggest is highlighted
        self.assertLess(self.html.index("Shell quoting"), self.html.index("Python script crashed"))

    def test_empty(self):
        html = report_html.cost_card({}, retro.KIND_LABELS, 0)
        self.assertIn("no tool errors", html)


class PluginRunsAreNotWorkTest(unittest.TestCase):
    def test_apply_and_retro_runs_are_not_prompts(self):
        for txt in ("/agent-retro:apply --all-projects", "<command-name>/agent-retro:apply</command-name>",
                    "/agent-retro:retro", "/retro"):
            self.assertFalse(retro.is_human_prompt({"turnOrigin": "human"}, txt), txt)
        for txt in ("/retrospective notes please", "/apply the patch", "<command-name>/beam</command-name>"):
            self.assertTrue(retro.is_human_prompt({"turnOrigin": "human"}, txt), txt)


if __name__ == "__main__":
    unittest.main()
