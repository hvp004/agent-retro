import os
import shutil
import sys
import tempfile
import unittest
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "plugins", "agent-retro", "scripts"))
import retro  # noqa: E402

FIXTURE = os.path.join(HERE, "fixtures", "sample-session.jsonl")


def session(prompts=10, calls=50, corrections=0, interrupts=0, rejections=0, denials=0, errors=0,
            retries=0, kinds=None):
    return {
        "prompts": prompts, "tool_calls": calls, "corrections": corrections, "interrupts": interrupts,
        "user_rejections": rejections, "permission_denials": denials, "tool_errors": errors,
        "retry_loops": retries, "error_kinds": Counter(kinds or {}),
    }


class ScoreTest(unittest.TestCase):
    def test_clean_session_is_100(self):
        self.assertEqual(retro.score(session()), 100)

    def test_points_lost_add_up(self):
        s = session(prompts=20, calls=200, corrections=2, interrupts=1, denials=2, errors=12,
                    kinds={"Bash:a": 4, "Edit:b": 2})
        value, parts = retro.score_parts(s)
        self.assertAlmostEqual(sum(p for _, p in parts.values()), 100 - value, delta=1)

    def test_user_friction_costs_more_than_recovered_errors(self):
        corrected = retro.score(session(corrections=1))
        errored = retro.score(session(errors=1))
        self.assertLess(corrected, errored)

    def test_small_session_with_two_errors_is_not_crushed(self):
        self.assertGreaterEqual(retro.score(session(prompts=2, calls=8, errors=2)), 75)

    def test_long_rough_session_scores_below_small_hiccup(self):
        rough = retro.score(session(prompts=90, calls=700, corrections=2, denials=1, errors=27,
                                    kinds={"Edit:stale": 9}))
        hiccup = retro.score(session(prompts=2, calls=8, errors=2))
        self.assertLess(rough, hiccup)
        self.assertLess(rough, 70)

    def test_repeated_errors_cost_more_than_distinct_ones(self):
        repeated = retro.score(session(errors=4, kinds={"Bash:x": 4}))
        distinct = retro.score(session(errors=4, kinds={"Bash:a": 1, "Bash:b": 1, "Bash:c": 1, "Bash:d": 1}))
        self.assertLess(repeated, distinct)

    def test_reasons_are_sorted_and_labelled(self):
        _, parts = retro.score_parts(session(prompts=5, corrections=2, errors=1))
        r = retro.reasons(parts)
        self.assertTrue(r[0].endswith("2 corrections"))
        self.assertTrue(all(x.startswith("-") for x in r))

    def test_error_key_ignores_paths_and_numbers(self):
        a = retro.error_key("Bash", "Exit code 2 ls: cannot access '/tmp/a1/x': No such file")
        b = retro.error_key("Bash", "Exit code 2 ls: cannot access '/tmp/b7/y': No such file")
        self.assertEqual(a, b)


class PromptFilterTest(unittest.TestCase):
    def test_retro_command_is_not_a_prompt(self):
        txt = "<command-message>agent-retro:retro</command-message>\n<command-name>/agent-retro:retro</command-name>"
        self.assertFalse(retro.is_human_prompt({"turnOrigin": "sdk"}, txt))
        self.assertFalse(retro.is_human_prompt({"turnOrigin": "human"}, "/agent-retro:retro"))

    def test_other_slash_commands_and_headless_prompts_count(self):
        self.assertTrue(retro.is_human_prompt({"turnOrigin": "human"}, "<command-name>/beam</command-name>"))
        self.assertTrue(retro.is_human_prompt({"turnOrigin": "sdk"}, "summarize the repo"))
        self.assertFalse(retro.is_human_prompt({"turnOrigin": "task_notification"}, "done"))


class CollectTest(unittest.TestCase):
    def test_current_session_is_excluded(self):
        root = tempfile.mkdtemp()
        try:
            proj = os.path.join(root, "proj")
            os.makedirs(proj)
            shutil.copy(FIXTURE, os.path.join(proj, "aaaa-1111.jsonl"))
            shutil.copy(FIXTURE, os.path.join(proj, "bbbb-2222.jsonl"))
            got = retro.collect(root, "", True, 36500, None, exclude="aaaa-1111")
            self.assertEqual([s["session_id"] for s in got], ["bbbb-2222"])
        finally:
            shutil.rmtree(root)


if __name__ == "__main__":
    unittest.main()
