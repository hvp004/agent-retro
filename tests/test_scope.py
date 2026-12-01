import json
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "plugins", "agent-retro", "scripts"))
import retro  # noqa: E402

HOME = os.path.join(os.sep, "home", "me")
PROJ = os.path.join(HOME, "proj")
OTHER = os.path.join(HOME, "other")


def user(text, cwd, ts):
    return {"type": "user", "cwd": cwd, "timestamp": ts, "turnOrigin": "human",
            "message": {"role": "user", "content": text}}


def call(mid, tid, name, cwd, ts, inp=None):
    return {"type": "assistant", "cwd": cwd, "timestamp": ts,
            "message": {"id": mid, "role": "assistant", "model": "m",
                        "content": [{"type": "tool_use", "id": tid, "name": name, "input": inp or {}}],
                        "usage": {"input_tokens": 1, "output_tokens": 10}}}


def result(tid, body, cwd, ts, err=False):
    return {"type": "user", "cwd": cwd, "timestamp": ts,
            "message": {"role": "user", "content": [{"type": "tool_result", "tool_use_id": tid,
                                                    "content": body, "is_error": err}]}}


# A session started in the home folder that moves into proj (two errors, one correction there),
# then on to another folder (one error there).
MOVING = [
    {"type": "ai-title", "aiTitle": "Moving session"},
    user("look at my projects", HOME, "2026-01-01T10:00:00Z"),
    call("m1", "t1", "Bash", HOME, "2026-01-01T10:00:01Z"),
    result("t1", "ok", PROJ, "2026-01-01T10:00:02Z"),                        # the call cd'd into proj: counts as home
    call("m2", "t2", "Bash", PROJ, "2026-01-01T10:01:00Z", {"command": "node x"}),
    result("t2", "Exit code 127\nnode: command not found", PROJ, "2026-01-01T10:01:01Z", True),
    call("m3", "t3", "Edit", PROJ, "2026-01-01T10:02:00Z"),
    result("t3", "<tool_use_error>String to replace not found in file.", PROJ, "2026-01-01T10:02:01Z", True),
    user("no, use the other file instead", PROJ, "2026-01-01T10:03:00Z"),
    call("m4", "t4", "Bash", OTHER, "2026-01-01T10:10:00Z"),
    result("t4", "Exit code 2\nls: cannot access 'x': No such file or directory", OTHER, "2026-01-01T10:10:01Z", True),
    {"type": "cost-state", "totalCostUSD": 1.5, "totalLinesAdded": 10, "totalLinesRemoved": 2},
]

# A session that only ran /retro inside proj.
RETRO_ONLY = [
    {"type": "user", "cwd": PROJ, "timestamp": "2026-01-02T09:00:00Z", "turnOrigin": "sdk",
     "message": {"role": "user", "content": "<command-name>/agent-retro:retro</command-name>"}},
    call("r1", "r1t", "Bash", PROJ, "2026-01-02T09:00:01Z"),
    result("r1t", "ok", PROJ, "2026-01-02T09:00:02Z"),
]


class ScopeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = tempfile.mkdtemp()
        started_in_home = os.path.join(cls.root, retro.project_dir_name(HOME))
        started_in_proj = os.path.join(cls.root, retro.project_dir_name(PROJ))
        os.makedirs(started_in_home)
        os.makedirs(started_in_proj)
        cls.moving = os.path.join(started_in_home, "moving-1111.jsonl")
        for path, lines in ((cls.moving, MOVING),
                            (os.path.join(started_in_proj, "retro-2222.jsonl"), RETRO_ONLY)):
            with open(path, "w", encoding="utf-8") as f:
                f.write("\n".join(json.dumps(x) for x in lines) + "\n")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.root)

    def test_in_scope(self):
        scope = retro.norm_dir(PROJ)
        self.assertTrue(retro.in_scope(PROJ, scope))
        self.assertTrue(retro.in_scope(os.path.join(PROJ, "sub"), scope))
        self.assertFalse(retro.in_scope(PROJ + "-old", scope))   # a sibling with a shared prefix is not inside
        self.assertFalse(retro.in_scope(HOME, scope))
        self.assertTrue(retro.in_scope(HOME, None))

    def test_unscoped_counts_everything(self):
        s = retro.analyze_session(self.moving)
        self.assertEqual((s["prompts"], s["tool_calls"], s["tool_errors"]), (2, 4, 3))
        self.assertFalse(s["partial"])
        self.assertEqual(s["cost_usd"], 1.5)

    def test_scoped_counts_only_work_in_the_folder(self):
        s = retro.analyze_session(self.moving, retro.norm_dir(PROJ))
        self.assertEqual((s["prompts"], s["tool_calls"], s["tool_errors"]), (1, 2, 2))
        self.assertEqual(s["corrections"], 0)          # first prompt in scope is never a correction
        self.assertEqual(dict(s["error_kind_counts"]), {"missing_dependency": 1, "edit_mismatch": 1})
        self.assertTrue(s["partial"])
        self.assertIsNone(s["cost_usd"])               # Claude Code only records cost for the whole session
        self.assertEqual(s["output_tokens"], 20)

    def test_collect_finds_session_started_elsewhere_and_skips_retro_only(self):
        got = retro.collect(self.root, PROJ, False, 36500, None)
        self.assertEqual([s["session_id"] for s in got], ["moving-1111"])
        self.assertEqual(got[0]["project"], retro.project_dir_name(HOME))

    def test_collect_counts_tool_work_without_prompts(self):
        # the session typed no prompt in OTHER but ran a (failing) command there: that work belongs to OTHER
        got = retro.collect(self.root, OTHER, False, 36500, None)
        self.assertEqual([(s["session_id"], s["prompts"], s["tool_errors"]) for s in got], [("moving-1111", 0, 1)])

    def test_collect_unrelated_folder_is_empty(self):
        self.assertEqual(retro.collect(self.root, os.path.join(HOME, "nothing-here"), False, 36500, None), [])

    def test_report_names_the_scope(self):
        rep = retro.report(retro.collect(self.root, PROJ, False, 36500, None), PROJ)
        self.assertEqual(rep["scope"], PROJ)
        self.assertIn("(part)", retro.markdown(rep))


if __name__ == "__main__":
    unittest.main()
