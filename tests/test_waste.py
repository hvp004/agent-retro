import json
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "plugins", "agent-retro", "scripts"))
import retro  # noqa: E402

TRACEBACK = "Exit code 1\nTraceback (most recent call last):\n  File \"x.py\", line 1\nKeyError: 'a'"


def req(mid, out, ctx, calls=()):
    return {"type": "assistant", "message": {"id": mid, "role": "assistant", "model": "m",
            "content": [{"type": "tool_use", "id": c, "name": "Bash", "input": {"command": c}} for c in calls],
            "usage": {"output_tokens": out, "input_tokens": 0, "cache_creation_input_tokens": 0,
                      "cache_read_input_tokens": ctx}}}


def results(*pairs):
    return {"type": "user", "message": {"role": "user", "content": [
        {"type": "tool_result", "tool_use_id": t, "content": body, "is_error": err} for t, body, err in pairs]}}


def prompt(text):
    return {"type": "user", "message": {"role": "user", "content": text}}


def analyze(lines):
    fd, path = tempfile.mkstemp(suffix=".jsonl")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write("\n".join(json.dumps(x) for x in lines) + "\n")
    try:
        return retro.analyze_session(path)
    finally:
        os.remove(path)


class WasteTest(unittest.TestCase):
    def test_failed_call_costs_its_own_output_and_the_recovery_request(self):
        s = analyze([prompt("go"), req("m1", 100, 1000, ["t1"]), results(("t1", TRACEBACK, True)),
                     req("m2", 50, 2000)])
        w = s["waste"]["python_error"]
        self.assertEqual((w["events"], w["extra_requests"], w["output_tokens"], w["context_tokens"]), (1, 1, 150, 2000))
        self.assertEqual((s["requests"], s["context_tokens"]), (2, 3000))

    def test_results_returned_together_share_the_recovery_request(self):
        s = analyze([prompt("go"), req("m1", 100, 1000, ["t1", "t2"]),
                     results(("t1", TRACEBACK, True), ("t2", "ok", False)), req("m2", 40, 2000)])
        w = s["waste"]["python_error"]
        self.assertEqual(w["extra_requests"], 0.5)
        self.assertEqual(w["output_tokens"], 50 + 20)       # half of m1 (two calls) + half of m2
        self.assertEqual(w["context_tokens"], 1000)

    def test_correction_costs_the_turn_before_it(self):
        s = analyze([prompt("build it"), req("m1", 10, 100), req("m2", 20, 200),
                     prompt("no, use the other file"), req("m3", 5, 300)])
        w = s["waste"]["corrections"]
        self.assertEqual((w["events"], w["extra_requests"], w["output_tokens"], w["context_tokens"]), (1, 2, 30, 300))

    def test_denials_and_successes_cost_nothing(self):
        s = analyze([prompt("go"), req("m1", 100, 1000, ["t1", "t2"]),
                     results(("t1", "Permission for this action was denied", True), ("t2", "ok", False)),
                     req("m2", 50, 2000)])
        self.assertEqual(s["waste"], {})

    def test_summary_dollars_and_shares(self):
        a = {"requests": 10, "cost_usd": 1.0, "output_tokens": 1000, "context_tokens": 10000,
             "waste": {"python_error": {"events": 2, "extra_requests": 2, "output_tokens": 100, "context_tokens": 1000}}}
        b = {"requests": 10, "cost_usd": None, "output_tokens": 1000, "context_tokens": 10000,
             "waste": {"shell_quoting": {"events": 1, "extra_requests": 1, "output_tokens": 300, "context_tokens": 500}}}
        w = retro.waste_summary([a, b])
        self.assertEqual(w["by_kind"]["python_error"]["usd"], 0.2)       # 2 requests at its own $0.10
        self.assertEqual(w["by_kind"]["shell_quoting"]["usd"], 0.1)      # no cost: the median rate
        self.assertEqual(w["share_pct"]["requests"], 15.0)
        self.assertEqual(w["share_pct"]["output_tokens"], 20.0)
        self.assertEqual(list(w["by_kind"]), ["python_error", "shell_quoting"])


def hist_entry(sid, start, tool_calls, kinds, corrections=0, waste=None):
    return {"session_id": sid, "scope": "*", "start": start, "score": 80,
            "counts": {"tool_calls": tool_calls, "corrections": corrections}, "error_kinds": kinds, "waste": waste or {}}


class EffectTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        with open(os.path.join(self.dir, "CLAUDE.md"), "w", encoding="utf-8") as f:
            f.write("# P\n\n## From agent-retro (2026-01-10)\n\n- " + retro.RULES["shell_quoting"] +
                    "\n- Keep the existing endpoints unless asked.\n\n## Other notes\n\n- not a rule\n")

    def tearDown(self):
        shutil.rmtree(self.dir)

    def test_applied_rules_are_found_and_mapped_to_kinds(self):
        rules = [r for r in retro.applied_rules(retro.rule_targets(self.dir)) if r["where"] == "project"]
        self.assertEqual([(r["date"], r["kind"]) for r in rules],
                         [("2026-01-10", "shell_quoting"), ("2026-01-10", "corrections")])

    def test_before_after_verdicts(self):
        hist = {}
        for i, (start, n) in enumerate([("2026-01-05", 3), ("2026-01-06", 3), ("2026-01-11", 0), ("2026-01-12", 1),
                                        ("2026-01-13", 0)]):
            e = hist_entry(f"s{i}", start + "T10:00:00+00:00", 50, {"shell_quoting": n}, corrections=1)
            hist[(e["session_id"], "*")] = e
        eff = {e["kind"]: e for e in retro.rules_effect(hist, None, self.dir) if e["where"] == "project"}
        self.assertEqual(eff["shell_quoting"]["before"]["per_session"], 3.0)
        self.assertEqual(eff["shell_quoting"]["after"]["per_session"], 0.33)
        self.assertEqual(eff["shell_quoting"]["verdict"], "fewer")
        self.assertEqual(eff["corrections"]["verdict"], "about the same")

    def test_too_early_with_few_sessions_after(self):
        hist = {("a", "*"): hist_entry("a", "2026-01-05T10:00:00+00:00", 50, {"shell_quoting": 3}),
                ("b", "*"): hist_entry("b", "2026-01-11T10:00:00+00:00", 50, {"shell_quoting": 0})}
        eff = [e for e in retro.rules_effect(hist, None, self.dir) if e["kind"] == "shell_quoting"]
        self.assertEqual(eff[0]["verdict"], "too early")

    def test_rules_for_counted_signals_read_the_session_counts(self):
        # "plan first" targets interrupts, which are a session count, not an error kind
        with open(os.path.join(self.dir, "CLAUDE.md"), "w", encoding="utf-8") as f:
            f.write("## From agent-retro (2026-01-10)\n\n- " + retro.RULES["interrupts"] + "\n")
        hist = {}
        for i, (start, n) in enumerate([("2026-01-05", 2), ("2026-01-06", 4), ("2026-01-11", 0), ("2026-01-12", 1),
                                        ("2026-01-13", 0)]):
            e = hist_entry(f"s{i}", start + "T10:00:00+00:00", 50, {})
            e["counts"]["interrupts"] = n
            hist[(e["session_id"], "*")] = e
        eff = [e for e in retro.rules_effect(hist, None, self.dir) if e["kind"] == "interrupts" and e["where"] == "project"]
        self.assertEqual(eff[0]["before"]["per_session"], 3.0)
        self.assertEqual(eff[0]["after"]["per_session"], 0.33)
        self.assertEqual(eff[0]["verdict"], "fewer")


if __name__ == "__main__":
    unittest.main()
