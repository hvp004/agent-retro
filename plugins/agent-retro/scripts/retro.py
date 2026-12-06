#!/usr/bin/env python3
"""agent-retro: score Claude Code sessions from the local JSONL logs in ~/.claude/projects.

Stdlib only. Reads logs, never writes to them, never sends anything over the network.

Usage:
  retro.py [--cwd PATH | --all-projects] [--days N] [--session ID] [--format md|json] [--root DIR]
"""
import argparse
import json
import math
import os
import pathlib
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone

# --- signals --------------------------------------------------------------------------------

INTERRUPT_RE = re.compile(r"\[Request interrupted by user")
REJECT_RE = re.compile(r"doesn't want to proceed with this tool use|user rejected|tool use was rejected", re.I)
DENIED_RE = re.compile(r"Permission for this (action|command) was denied|permission (was )?denied", re.I)
EXIT_RE = re.compile(r"^Exit code (\d+)", re.M)
# A user prompt that pushes back on what the agent just did. Heuristic on purpose: cheap, local, explainable.
CORRECTION_RE = re.compile(
    r"^\s*(no\b|nope\b|stop\b|wait\b|don'?t\b|do not\b|never\b|wrong\b|that'?s (not|wrong)|not what|"
    r"undo\b|revert\b|why did you|i said\b|i told you|instead\b)",
    re.I,
)
SYSTEMISH_RE = re.compile(r"^\s*<(system-reminder|command-|local-command|task-notification)", re.I)
# Test runs: which commands run a test suite, and how to read pass/fail from their output. The exit code
# alone is unreliable (output is often piped through `tail`), so the verdict comes from the text.
# Only an actual invocation counts: the runner at the start of a command (or after ;, &&, |, a `python -m`, or a
# launcher such as npx / uv run). A heredoc that merely writes `import unittest` into a file is not a test run.
TEST_CMD_RE = re.compile(
    r"(?:^|[;&|]\s*|\bpython[\d.]*(?:\s+-[A-Za-z]+)*\s+-m\s+|\b(?:npx|uv run|poetry run|pipenv run)\s+)"
    r"(pytest|unittest|npm (?:run )?test|yarn test|pnpm test|go test|cargo test|dotnet test|"
    r"jest|vitest|rspec|phpunit|mvn test|gradle test)\b", re.M)
TEST_FAIL_RE = re.compile(r"FAILED \(|\b\d+ failed\b|Tests:\s+\d+ failed|test result: FAILED|^FAIL\b|BUILD FAILURE",
                          re.M)
# "N passed" only counts on a line that reports no failures: pytest prints "2 failed, 5 passed".
TEST_PASS_RE = re.compile(r"^OK( \(|\s*$)|^(?!.*\b\d+ failed).*\b\d+ passed\b|Tests:\s+\d+ passed|test result: ok|"
                          r"^PASS\b|BUILD SUCCESS", re.M)
# Undoing a change through git instead of another edit.
GIT_RESTORE_RE = re.compile(r"\bgit\s+(?:restore\s+(?!--staged)\S|checkout\s+(?:\S+\s+)?--\s+\S)")
# Running this plugin's own commands (/agent-retro:retro, /agent-retro:apply, or bare /retro) is not work to score.
RETRO_CMD_RE = re.compile(r"^\s*(<command-name>)?/(agent-retro:(retro|apply)|retro)\b|<command-name>/(agent-retro:(retro|apply)|retro)\b")


def native_path(p):
    """Turn a Git Bash / MSYS / Cygwin path (/c/Users/x, /cygdrive/c/Users/x) into C:\\Users\\x on Windows."""
    if os.name == "nt":
        m = re.match(r"^/(?:cygdrive/|mnt/)?([A-Za-z])(/.*)?$", p or "")
        if m:
            return m.group(1).upper() + ":" + (m.group(2) or "/").replace("/", "\\")
    return p


def norm_dir(p):
    """Comparable form of a folder path: native separators, no trailing slash, case-folded on Windows."""
    return os.path.normcase(os.path.normpath(native_path(p)))


def in_scope(cwd, scope):
    """True if `cwd` is the folder `scope` (already norm_dir'd) or inside it. No scope means everything."""
    if scope is None:
        return True
    if not cwd:
        return False
    c = norm_dir(cwd)
    return c == scope or c.startswith(scope.rstrip(os.sep) + os.sep)


def project_dir_name(cwd):
    """Claude Code names a project's log folder after its path with every non-alphanumeric char -> '-'."""
    return re.sub(r"[^A-Za-z0-9]", "-", native_path(cwd))


def is_human_prompt(d, txt):
    """True for a prompt the user actually typed, not text Claude Code injected into the user role."""
    if d.get("isMeta") or d.get("isCompactSummary") or d.get("isVisibleInTranscriptOnly"):
        return False  # skill loads, compaction summaries, transcript-only notes
    origin = d.get("turnOrigin")
    if origin is not None and origin not in ("human", "sdk"):
        return False  # e.g. task_notification from a background task; "sdk" is a headless `claude -p` prompt
    if RETRO_CMD_RE.search(txt):
        return False  # running /retro is not part of the work being scored
    if txt.lstrip().startswith("<command-"):
        return True   # a slash command the user typed
    return not SYSTEMISH_RE.match(txt)


def parse_ts(s):
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00"))
    except (AttributeError, ValueError):
        return None


def text_of(content):
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        out = []
        for b in content:
            if isinstance(b, dict):
                if b.get("type") == "text":
                    out.append(b.get("text", ""))
                elif b.get("type") == "tool_result":
                    out.append(text_of(b.get("content")))
            elif isinstance(b, str):
                out.append(b)
        return "\n".join(out)
    return ""


def snippet(s, n=80):
    s = " ".join((s or "").split())
    return s if len(s) <= n else s[: n - 1] + "…"


# --- error kinds -------------------------------------------------------------------------------
#
# Each tool error (other than permission denials and rejections) is sorted into one named kind, first
# match wins. A kind has a label, the patterns that identify it, optional patterns that pull out a
# detail worth naming in the fix (which tool is missing, which site is blocked), and the fix itself.

ERROR_KINDS = [
    ("blocked_command", "Command blocked before it ran",
     [r"<tool_use_error>Blocked:", r"Quoted text in this command can'?t be checked", r"requires approval",
      r"not allowed due to safety restrictions"],
     [],
     "Keep commands simple and single-purpose: split compound commands, and don't sleep-poll; wait on the result instead."),
    ("edit_mismatch", "Edit didn't match the file",
     [r"File has been modified since read", r"String to replace not found", r"has not been read yet",
      r"Read it (again|first) before"],
     [],
     "Re-read a file right before editing it, especially after a script or formatter touched it, and copy the exact "
     "text (watch non-ASCII characters such as dashes and arrows)."),
    ("shell_quoting", "Shell quoting or syntax broke",
     [r"unexpected EOF while looking for matching", r"syntax error near unexpected token",
      r"backslash not last character", r"ParserError", r"string is missing the terminator", r"Missing closing",
      r"You must provide a value expression", r"unterminated (quoted )?string"],
     [],
     "Write multi-line scripts to a file and run the file, instead of inlining them in `bash -c` or PowerShell one-liners."),
    ("missing_dependency", "Missing tool or package",
     [r"command not found", r"is not recognized as (the name of a cmdlet|an internal or external command)",
      r"\bis not installed\b", r"which: no \S+ in", r"No module named", r"ModuleNotFoundError"],
     [r"(\S+): command not found", r"The term '([^']+)' is not recognized", r"'([^']+)' is not recognized as an internal",
      r"([\w.+-]+) is not installed", r"which: no (\S+?)(?:\.exe)? in", r"No module named '([^'.]+)"],
     "Install what's missing ({details}), or add a CLAUDE.md line naming what to use instead so the agent stops trying it."),
    ("blocked_site", "Website blocked",
     [r"not accessible to our user agent", r"site is not allowed"],
     [r"user agent: \['([^']+)'", r"(\w[\w.-]+\.\w+) is not allowed"],
     "Add a CLAUDE.md line telling the agent not to search or fetch {details}; name an alternative source if there is one."),
    ("path_not_found", "File or folder not found",
     [r"No such file or directory", r"cannot access", r"Cannot find path", r"cannot stat", r"does not exist",
      r"cannot find the path", r"FileNotFoundError"],
     [],
     "List the folder before using a path. On Windows, mixing Git Bash paths (/c/...) and Windows paths (C:\\...) is a "
     "common cause; say in CLAUDE.md which form to use."),
    ("python_error", "Python script crashed",
     [r"Traceback \(most recent call last\)", r"\b(SyntaxError|IndentationError)\b", r'^\s*File "[^"]+", line \d+'],
     [r"\n\s*(?:\w+\.)*([A-Z]\w*(?:Error|Exception))\b"],
     "Run Python from a .py file so the failing line is clear, and check inputs (JSON, encodings, data shapes) before using them."),
    ("bad_arguments", "Wrong command arguments",
     [r"accepts \d+ arg", r"invalid argument", r"Cannot validate argument", r"InputValidationError",
      r"unknown (flag|option)", r"unrecognized arguments"],
     [],
     "Check a command's --help before calling it with new flags or arguments."),
]
KIND_LABELS = {k: label for k, label, _, _, _ in ERROR_KINDS}
KIND_LABELS["other"] = "Other errors"
_KIND_RE = [(k, re.compile("|".join(pats), re.I | re.M), [re.compile(x) for x in dets]) for k, _, pats, dets, _ in ERROR_KINDS]


def classify_error(body):
    """Return (kind, detail) for one error message; detail is e.g. the missing tool or blocked site, or None."""
    body = body or ""
    for kind, pat, dets in _KIND_RE:
        if pat.search(body):
            for d in dets:
                m = d.search(body)
                if m:
                    return kind, m.group(1).strip("'\"")
            return kind, None
    return "other", None


# --- progress signals: undone edits and test runs ---------------------------------------------------

def test_verdict(body):
    """"pass" / "fail" from a test run's output, or None if it can't tell. When both appear (other commands
    chained after the tests), the marker nearest the end wins: test runners print their verdict last."""
    last_fail = max((m.end() for m in TEST_FAIL_RE.finditer(body)), default=-1)
    last_pass = max((m.end() for m in TEST_PASS_RE.finditer(body)), default=-1)
    if last_fail < 0 and last_pass < 0:
        return None
    return "fail" if last_fail > last_pass else "pass"


def progress_signals(s, name, inp, body, is_error, edits_done, test_state):
    """Update undone-edit and test-run counts for one tool result. Returns True when the result is a failing
    test run, which is then counted as a test result rather than as a tool error."""
    if name == "Edit" and not is_error:
        f, old, new = inp.get("file_path"), inp.get("old_string") or "", inp.get("new_string") or ""
        if any(po == new and pn == old for po, pn in edits_done[f]):
            s["reverted_edits"] += 1          # this edit puts back exactly what an earlier edit replaced
        edits_done[f].append((old, new))
        return False
    if name not in ("Bash", "PowerShell"):
        return False
    cmd = inp.get("command") or ""
    if GIT_RESTORE_RE.search(cmd) and not is_error:
        s["reverted_edits"] += 1              # thrown away through git
    m = TEST_CMD_RE.search(cmd)
    if not m:
        return False
    runner = m.group(1).split()[0]
    verdict = test_verdict(body)
    s["test_runs"] += 1
    if verdict == "fail":
        s["test_runs_failed"] += 1
    elif verdict == "pass" and test_state.get(runner) == "fail":
        s["red_to_green"] += 1                # a failing suite was fixed
    if verdict:
        test_state[runner] = verdict
    return verdict == "fail" and is_error


# --- per-session analysis -------------------------------------------------------------------

def analyze_session(path, scope=None):
    """Score one session. With `scope` (a norm_dir path), only work done in that folder or below counts:
    each log line carries the folder Claude was working in, so a session that started elsewhere still
    contributes the part it spent in the project, and a session that moved on contributes only that part."""
    s = {
        "session_id": os.path.splitext(os.path.basename(path))[0],
        "title": None, "first_prompt": None, "start": None, "end": None,
        "prompts": 0, "interrupts": 0, "corrections": 0, "correction_snippets": [],
        "tool_calls": 0, "tool_errors": 0, "permission_denials": 0, "user_rejections": 0,
        "failed_commands": 0, "retry_loops": 0,
        "tools": Counter(), "tool_error_by_tool": Counter(), "error_samples": Counter(), "error_keys": Counter(),
        "error_kind_counts": Counter(), "error_kind_details": defaultdict(Counter),
        "input_tokens": 0, "output_tokens": 0, "cache_read_tokens": 0, "cost_usd": None,
        "lines_added": 0, "lines_removed": 0, "models": Counter(), "sidechain_tool_calls": 0,
        "partial": False, "scope_share": 1.0, "retro_runs": 0,
        "reverted_edits": 0, "test_runs": 0, "test_runs_failed": 0, "red_to_green": 0, "tests_left_failing": 0,
        "requests": 0, "context_tokens": 0, "waste": {},
    }
    tool_names = {}          # tool_use_id -> (name, input-json)
    seen_msg_ids = set()     # assistant messages can be split across several log lines
    last_failed_call = None  # (name, input) of the previous failed call, for retry-loop detection
    cur_cwd = None           # folder of the most recent line that recorded one
    call_inputs = {}         # tool_use_id -> input dict, for edits and shell commands
    edits_done = defaultdict(list)   # file -> [(old_string, new_string)] of edits that succeeded
    test_state = {}          # test runner -> "pass" / "fail" of its latest run with a readable verdict
    lines_total = lines_here = 0
    msg_usage = {}           # assistant message id -> (output tokens, context tokens sent)
    call_msg = {}            # tool_use_id -> assistant message id that made the call
    calls_in_msg = Counter() # assistant message id -> number of tool calls in it
    pending = []             # (kind, share): failed calls whose recovery request hasn't been seen yet
    turn_reqs = []           # (output, context) of requests since the user's last prompt

    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            try:
                d = json.loads(line)
            except ValueError:
                continue
            t = d.get("type")
            if d.get("cwd"):
                cur_cwd = d["cwd"]
                lines_total += 1
            here = in_scope(cur_cwd, scope)
            if d.get("cwd") and here:
                lines_here += 1
            ts = parse_ts(d.get("timestamp"))
            if ts and here:
                s["start"] = min(s["start"], ts) if s["start"] else ts
                s["end"] = max(s["end"], ts) if s["end"] else ts

            if t == "ai-title" and d.get("aiTitle"):
                s["title"] = d["aiTitle"]
            elif t == "cost-state":
                s["cost_usd"] = d.get("totalCostUSD", s["cost_usd"])
                s["lines_added"] = d.get("totalLinesAdded", s["lines_added"]) or 0
                s["lines_removed"] = d.get("totalLinesRemoved", s["lines_removed"]) or 0

            msg = d.get("message")
            if not isinstance(msg, dict):
                continue
            side = bool(d.get("isSidechain"))
            content = msg.get("content")

            if t == "assistant":
                if not here:
                    for b in content if isinstance(content, list) else []:
                        if isinstance(b, dict) and b.get("type") == "tool_use":
                            tool_names[b.get("id")] = (b.get("name", "?"), "", False)
                    continue
                mid = msg.get("id")
                u = msg.get("usage") or {}
                if mid and mid not in seen_msg_ids and not side:
                    out_t = u.get("output_tokens") or 0
                    ctx_t = ((u.get("input_tokens") or 0) + (u.get("cache_creation_input_tokens") or 0)
                             + (u.get("cache_read_input_tokens") or 0))
                    msg_usage[mid] = (out_t, ctx_t)
                    s["requests"] += 1
                    s["context_tokens"] += ctx_t
                    turn_reqs.append((out_t, ctx_t))
                    for kind, share in pending:      # this request exists to read the error and recover
                        add_waste(s, kind, req=share, out=out_t * share, ctx=ctx_t * share)
                    pending = []
                if mid and mid not in seen_msg_ids:
                    seen_msg_ids.add(mid)
                    s["input_tokens"] += (u.get("input_tokens") or 0) + (u.get("cache_creation_input_tokens") or 0)
                    s["cache_read_tokens"] += u.get("cache_read_input_tokens") or 0
                    s["output_tokens"] += u.get("output_tokens") or 0
                    if msg.get("model"):
                        s["models"][msg["model"]] += 1
                for b in content if isinstance(content, list) else []:
                    if isinstance(b, dict) and b.get("type") == "tool_use":
                        name = b.get("name", "?")
                        tool_names[b.get("id")] = (name, json.dumps(b.get("input"), sort_keys=True)[:500], True)
                        if not side:
                            call_msg[b.get("id")] = mid
                            calls_in_msg[mid] += 1
                        if name in ("Edit", "Bash", "PowerShell") and isinstance(b.get("input"), dict):
                            call_inputs[b.get("id")] = b["input"]
                        if side:
                            s["sidechain_tool_calls"] += 1
                        else:
                            s["tool_calls"] += 1
                            s["tools"][name] += 1

            elif t == "user":
                blocks = content if isinstance(content, list) else [content]
                results = [b for b in blocks if isinstance(b, dict) and b.get("type") == "tool_result"]
                if results:
                    for r in results:
                        body = text_of(r.get("content"))
                        name, inp, call_here = tool_names.get(r.get("tool_use_id"), ("?", "", here))
                        if not call_here:
                            continue  # the call was made outside the scope folder
                        if INTERRUPT_RE.search(body) and not side:
                            s["interrupts"] += 1
                        inp_d = call_inputs.get(r.get("tool_use_id"), {})
                        if not side and progress_signals(s, name, inp_d, body, bool(r.get("is_error")),
                                                         edits_done, test_state):
                            continue  # a failing test run is a test result, not a tool error
                        if not r.get("is_error"):
                            last_failed_call = None
                            continue
                        if side:
                            continue
                        s["tool_errors"] += 1
                        s["tool_error_by_tool"][name] += 1
                        if REJECT_RE.search(body):
                            s["user_rejections"] += 1
                        elif DENIED_RE.search(body):
                            s["permission_denials"] += 1
                        m = EXIT_RE.search(body)
                        if m and m.group(1) != "0":
                            s["failed_commands"] += 1
                        s["error_samples"][f"{name}: {snippet(body, 90)}"] += 1
                        if not (REJECT_RE.search(body) or DENIED_RE.search(body)):
                            s["error_keys"][error_key(name, body)] += 1
                            kind, detail = classify_error(body)
                            s["error_kind_counts"][kind] += 1
                            cm = call_msg.get(r.get("tool_use_id"))
                            own = msg_usage.get(cm, (0, 0))[0] / max(calls_in_msg[cm], 1) if cm else 0
                            add_waste(s, kind, events=1, out=own)    # writing the call that failed
                            pending.append((kind, 1 / len(results)))  # shared if results came back together
                            if detail:
                                s["error_kind_details"][kind][detail] += 1
                        if last_failed_call == (name, inp):
                            s["retry_loops"] += 1
                        last_failed_call = (name, inp)
                    continue

                txt = text_of(content)
                if side or not here or not txt.strip():
                    continue
                if INTERRUPT_RE.search(txt):
                    s["interrupts"] += 1
                    continue
                if RETRO_CMD_RE.search(txt):
                    s["retro_runs"] += 1
                if not is_human_prompt(d, txt):
                    continue
                s["prompts"] += 1
                if s["first_prompt"] is None:
                    s["first_prompt"] = snippet(txt, 70)
                elif CORRECTION_RE.match(txt):
                    s["corrections"] += 1
                    # upper bound: everything since the previous prompt is the work you pushed back on
                    add_waste(s, "corrections", events=1, req=len(turn_reqs),
                              out=sum(o for o, _ in turn_reqs), ctx=sum(c for _, c in turn_reqs))
                    if len(s["correction_snippets"]) < 3:
                        s["correction_snippets"].append(snippet(txt, 70))
                turn_reqs = []
    s["tests_left_failing"] = sum(1 for v in test_state.values() if v == "fail")
    s["waste"] = {k: {kk: round(vv, 1) if isinstance(vv, float) else vv for kk, vv in v.items()}
                  for k, v in s["waste"].items()}
    if scope is not None and lines_total:
        s["scope_share"] = round(lines_here / lines_total, 2)
        s["partial"] = 0 < lines_here < lines_total
        if s["partial"]:
            # Claude Code records cost and line counts for the whole session only
            s["cost_usd"] = None
            s["lines_added"] = s["lines_removed"] = None
    s["score"], parts = score_parts(s)
    s["score_reasons"] = reasons(parts)
    return s


# --- scoring -----------------------------------------------------------------------------------
#
# Friction the *user* felt (corrections, interrupts, rejections) is measured per prompt; friction the
# *agent* hit on its own (denials, errors, retries) per tool call. Both get a prior (PROMPT_PRIOR,
# CALL_PRIOR) so a tiny session with one or two hiccups isn't punished like a long one full of them.
# score = 100 * exp(-SCALE * friction); every point lost is attributed back to the signal that caused it.

HUMAN_WEIGHTS = {"corrections": 6.0, "interrupts": 5.0, "user_rejections": 3.0}
AGENT_WEIGHTS = {"permission_denials": 2.0, "retry_loops": 3.0, "repeat_errors": 1.5, "other_errors": 1.0,
                 "reverted_edits": 2.0, "tests_left_failing": 3.0}
PROMPT_PRIOR = 6      # pseudo-prompts with no friction
CALL_PRIOR = 80       # pseudo-tool-calls with no errors: errors the agent recovered from alone are cheap
AGENT_SHARE = 8.0     # converts per-call agent friction to the per-prompt scale
VOLUME = 0.10         # log-damped term for the total amount of friction, so long rough sessions still sink
SCALE = 0.55          # tuned on 22 real sessions: median ~84, roughest ~50

LABELS = {
    "corrections": "correction", "interrupts": "interrupt", "user_rejections": "rejected tool call",
    "permission_denials": "permission denial", "retry_loops": "identical retry",
    "repeat_errors": "repeated error", "other_errors": "tool error",
    "reverted_edits": "undone edit", "tests_left_failing": "failing test suite",
}


def error_key(name, body):
    """Collapse an error message to a rough kind: drop paths, numbers and quoted bits."""
    t = re.sub(r"[A-Za-z]:\\\S+|/\S+|'[^']*'|\"[^\"]*\"|\d+", "_", body or "")
    return f"{name}:{' '.join(t.split())[:50]}"


def score_parts(s):
    """Return {signal: (count, points_lost)} and the score. Points lost sum to 100 - score."""
    counts = {k: s[k] for k in HUMAN_WEIGHTS}
    counts["permission_denials"] = s["permission_denials"]
    counts["reverted_edits"] = s.get("reverted_edits", 0)
    counts["tests_left_failing"] = s.get("tests_left_failing", 0)
    counts["retry_loops"] = s["retry_loops"]
    counts["repeat_errors"] = sum(n - 1 for n in s["error_keys"].values() if n > 1)
    counts["other_errors"] = max(0, s["tool_errors"] - s["permission_denials"] - s["user_rejections"]
                                 - counts["repeat_errors"])
    terms = {k: w * counts[k] / (s["prompts"] + PROMPT_PRIOR) for k, w in HUMAN_WEIGHTS.items()}
    terms.update({k: AGENT_SHARE * w * counts[k] / (s["tool_calls"] + CALL_PRIOR) for k, w in AGENT_WEIGHTS.items()})
    rate = SCALE * sum(terms.values())
    weights = {**HUMAN_WEIGHTS, **AGENT_WEIGHTS}
    volume = VOLUME * math.log1p(sum(weights[k] * counts[k] for k in weights))
    friction = rate + volume
    value = 100 * math.exp(-friction)
    lost = 100 - value
    # attribute lost points: the rate part by each signal's term, the volume part by each signal's raw points
    raw = {k: weights[k] * counts[k] for k in weights}
    raw_total = sum(raw.values()) or 1
    term_total = sum(terms.values()) or 1
    share = {k: (rate * terms[k] / term_total + volume * raw[k] / raw_total) / friction if friction else 0
             for k in weights}
    parts = {k: (counts[k], lost * share[k]) for k in weights if counts[k]}
    return round(value), parts


def reasons(parts, top=3):
    out = []
    for k, (n, pts) in sorted(parts.items(), key=lambda kv: -kv[1][1])[:top]:
        if round(pts) >= 1:
            label = LABELS[k] + ("s" if n != 1 else "")
            out.append(f"-{round(pts)}: {n} {label}")
    return out


def score(s):
    return score_parts(s)[0]


# --- cross-session findings -------------------------------------------------------------------

def kind_findings(sessions, min_count=2):
    """One finding per error kind that recurs, most frequent first."""
    counts, details, where = Counter(), defaultdict(Counter), Counter()
    for x in sessions:
        counts.update(x["error_kind_counts"])
        for k, c in x["error_kind_details"].items():
            details[k].update(c)
        for k in x["error_kind_counts"]:
            where[k] += 1
    out = []
    for kind, n in counts.most_common():
        if n < min_count or (kind == "other" and n < 5):
            continue
        top = details[kind].most_common(4)
        named = ", ".join(f"{d} ×{c}" if c > 1 else d for d, c in top)
        names = ", ".join(d for d, _ in top)
        fix = next((f for k, _, _, _, f in ERROR_KINDS if k == kind),
                   "Look at these errors together; they don't fit a known pattern yet.")
        out.append({
            "kind": kind,
            "issue": f"{KIND_LABELS[kind]}: {n} times in {where[kind]} session{'s' if where[kind] != 1 else ''}"
                     + (f" ({named})" if named else "") + ".",
            "count": n,
            "details": dict(top),
            "fix": fix.replace("{details}", names or "them"),
        })
    return out


def findings(sessions):
    """Recurring problems across sessions, most costly first, each with a concrete fix."""
    tot = lambda k: sum(x.get(k, 0) for x in sessions)
    out = []
    if tot("corrections") >= 2:
        out.append({
            "kind": "corrections", "count": tot("corrections") * 3,   # your time costs most
            "issue": f"You corrected the agent {tot('corrections')} times.",
            "examples": [c for x in sessions for c in x["correction_snippets"]][:3],
            "fix": "Turn repeated corrections into standing rules (CLAUDE.md or memory) so you don't have to say them again.",
        })
    if tot("interrupts") >= 2:
        out.append({
            "kind": "interrupts", "count": tot("interrupts") * 3,
            "issue": f"You interrupted the agent {tot('interrupts')} times.",
            "fix": "Interrupts usually mean the agent headed the wrong way; ask for a short plan before larger tasks.",
        })
    if tot("permission_denials") >= 2:
        out.append({
            "kind": "permission_denials", "count": tot("permission_denials") * 2,
            "issue": f"{tot('permission_denials')} tool calls were blocked by permission checks.",
            "fix": "If these were safe, allow them in .claude/settings.json (permissions.allow) so the agent stops "
                   "planning around them; if not, add a CLAUDE.md line telling the agent not to attempt them.",
        })
    if tot("retry_loops") >= 2:
        out.append({
            "kind": "retry_loops", "count": tot("retry_loops") * 2,
            "issue": f"The agent repeated an identical failing call {tot('retry_loops')} times.",
            "fix": "Add a CLAUDE.md rule: after a failed command, read the error and change the approach instead of retrying as-is.",
        })
    if tot("reverted_edits") >= 2:
        out.append({
            "kind": "reverted_edits", "count": tot("reverted_edits") * 2,
            "issue": f"The agent undid its own edits {tot('reverted_edits')} times.",
            "fix": "Undone edits are wasted work: ask for a short plan before larger changes, and have the agent run "
                   "the tests before changing code rather than after.",
        })
    left = [x for x in sessions if x.get("tests_left_failing")]
    if left:
        out.append({
            "kind": "tests_left_failing", "count": tot("tests_left_failing") * 3,
            "issue": f"Tests were still failing at the end of {len(left)} session{'s' if len(left) != 1 else ''}.",
            "fix": "Ask the agent to finish with a green test run, or to say plainly which tests still fail and why.",
        })
    out += kind_findings(sessions)
    out.sort(key=lambda f: -f["count"])
    for f in out:
        f["rule"] = rule_for(f)
    if not out:
        out.append({"kind": "none", "count": 0, "issue": "No recurring friction found.", "fix": "Nothing to change — keep going."})
    return out


# --- history --------------------------------------------------------------------------------------
#
# One line per scored session (per scope) in ~/.claude/agent-retro/history.jsonl, so scores outlive Claude Code's
# log cleanup and trends can span months. Only numbers and short labels are kept: never prompt text, session
# titles, error messages or file paths.

HISTORY_VERSION = 1
HISTORY_COUNTS = ("prompts", "interrupts", "corrections", "tool_calls", "tool_errors", "permission_denials",
                  "user_rejections", "failed_commands", "retry_loops", "reverted_edits", "test_runs",
                  "test_runs_failed", "red_to_green", "tests_left_failing", "input_tokens", "output_tokens",
                  "cache_read_tokens", "requests", "context_tokens")


def default_history_path():
    return os.path.join(os.path.expanduser("~"), ".claude", "agent-retro", "history.jsonl")


def scope_key(scope):
    return norm_dir(scope) if scope else "*"


def history_record(s, scope):
    """The summary of one scored session that is safe to keep: scores, counts and labels only."""
    return {
        "v": HISTORY_VERSION,
        "session_id": s["session_id"],
        "scope": scope_key(scope),
        "start": s["start"].isoformat() if s["start"] else None,
        "end": s["end"].isoformat() if s["end"] else None,
        "scored_at": datetime.now(timezone.utc).isoformat(),
        "score": s["score"],
        "score_reasons": s.get("score_reasons", []),
        "counts": {k: s.get(k, 0) for k in HISTORY_COUNTS},
        "waste": s.get("waste") or {},
        "error_kinds": dict(s.get("error_kind_counts", {})),
        "cost_usd": s.get("cost_usd"),
        "partial": s.get("partial", False),
    }


def load_history(path):
    out = {}
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                try:
                    r = json.loads(line)
                except ValueError:
                    continue
                if isinstance(r, dict) and r.get("session_id"):
                    out[(r["session_id"], r.get("scope", "*"))] = r
    except FileNotFoundError:
        pass
    return out


def save_history(path, sessions, scope):
    """Add or refresh this run's sessions; keep everything else. Returns the full history."""
    hist = load_history(path)
    for x in sessions:
        r = history_record(x, scope)
        hist[(r["session_id"], r["scope"])] = r
    tmp = path + ".tmp"
    try:
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        with open(tmp, "w", encoding="utf-8", newline="\n") as f:
            for r in sorted(hist.values(), key=lambda r: (r.get("start") or "", r["session_id"])):
                f.write(json.dumps(r, separators=(",", ":")) + "\n")
        os.replace(tmp, path)
    except OSError:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise
    return hist


def merge_history(path, sessions, scope):
    """This run's sessions on top of whatever history can be read, in memory only. Used when the history file
    can't be written (a read-only home folder, a sandbox): the report stays complete, nothing is saved."""
    try:
        hist = load_history(path)
    except OSError:
        hist = {}
    for x in sessions:
        r = history_record(x, scope)
        hist[(r["session_id"], r["scope"])] = r
    return hist


def weekly_trend(hist, scope, weeks=8):
    """Average score per week (Monday start) for this scope, oldest first, last `weeks` weeks with sessions."""
    key = scope_key(scope)
    by_week = defaultdict(list)
    for r in hist.values():
        if r.get("scope") != key or not r.get("start"):
            continue
        d = parse_ts(r["start"])
        if not d:
            continue
        monday = (d - timedelta(days=d.weekday())).date().isoformat()
        by_week[monday].append(r["score"])
    rows = [{"week": w, "sessions": len(v), "avg_score": round(sum(v) / len(v))} for w, v in sorted(by_week.items())]
    return rows[-weeks:]


# --- apply: findings -> CLAUDE.md lines --------------------------------------------------------------
#
# A "rule" is a one-line instruction for CLAUDE.md that addresses a finding. Plain text only (no quotes or
# backticks), so it reads well in the file and survives any shell. Findings without a fixed rule:
#   corrections        -> Claude drafts one from the examples in /agent-retro:apply
#   permission_denials -> never turned into allow rules automatically: in practice they come from safety checks

RULES = {
    "shell_quoting": "Write multi-line scripts to a file and run the file; don't inline them in bash -c or PowerShell one-liners.",
    "edit_mismatch": "Re-read a file right before editing it if a script or formatter may have changed it, and copy the exact text.",
    "missing_dependency": "These aren't installed here: {names}. Don't call them; use an alternative or ask before installing.",
    "blocked_site": "Don't search or fetch {names}; it's blocked for the agent.",
    "path_not_found": "List a folder before using a path inside it, and use one path style consistently.",
    "python_error": "Run Python from a .py file rather than inline, and check inputs such as JSON and text encodings before parsing them.",
    "bad_arguments": "Check a command's --help before using flags you haven't used in this project before.",
    "blocked_command": "Keep shell commands single-purpose: don't chain many steps in one call or sleep-poll for results.",
    "retry_loops": "After a command fails, read the error and change the approach before trying again.",
    "reverted_edits": "Before a larger change, outline the plan in two or three lines; run the tests before changing code.",
    "tests_left_failing": "Finish with a passing test run, or say plainly which tests still fail and why.",
    "interrupts": "Before a multi-step task, give a two or three line plan first.",
}
MANUAL_ONLY = {"permission_denials"}
RULES_HEADING = "## From agent-retro"


def rule_for(f):
    tmpl = RULES.get(f.get("kind"))
    if not tmpl:
        return None
    names = ", ".join(str(d) for d in (f.get("details") or {}))
    if "{names}" in tmpl and not names:
        return None
    return tmpl.replace("{names}", names)


def _norm(line):
    return " ".join(re.sub(r"^[\s*+-]+", "", line).split()).lower()


def rule_targets(cwd):
    return {"project": os.path.join(native_path(cwd), "CLAUDE.md"),
            "user": os.path.join(os.path.expanduser("~"), ".claude", "CLAUDE.md")}


def _read(path):
    try:
        with open(path, encoding="utf-8") as f:
            return f.read()
    except FileNotFoundError:
        return ""


def proposals(rep, cwd, limit=8):
    """Numbered CLAUDE.md lines for the top findings, marked if a target file already has them."""
    targets = rule_targets(cwd)
    existing = {k: {_norm(l) for l in _read(p).splitlines() if l.strip()} for k, p in targets.items()}
    out, manual, n = [], [], 0
    for f in rep.get("findings") or []:
        kind = f.get("kind")
        if kind in MANUAL_ONLY:
            manual.append({"finding": f["issue"], "why": "Blocked calls usually come from safety checks; review them "
                           "yourself instead of auto-allowing them."})
            continue
        if kind == "none" or (f.get("rule") is None and kind != "corrections"):
            continue
        n += 1
        line = f.get("rule")
        out.append({
            "id": n, "kind": kind, "finding": f["issue"], "line": line,
            "examples": f.get("examples") or [],
            "needs_wording": line is None,          # corrections: Claude drafts the line from the examples
            "already_in": [k for k in targets if line and _norm(line) in existing[k]],
        })
        if n >= limit:
            break
    return {"targets": targets, "proposals": out, "manual_review": manual}


def write_rules(path, lines):
    """Append lines under a dated agent-retro heading; skip lines the file already has. Returns what happened."""
    before = _read(path)
    have = {_norm(l) for l in before.splitlines() if l.strip()}
    added, skipped = [], []
    for line in lines:
        line = " ".join(str(line).split())
        if not line:
            continue
        (skipped if _norm(line) in have else added).append(line)
        have.add(_norm(line))
    if added:
        block = [f"{RULES_HEADING} ({datetime.now().date().isoformat()})", ""] + [f"- {l}" for l in added]
        # keep the file as it was, then exactly one blank line before the new block
        head = before.rstrip("\n") + "\n\n" if before.strip() else ""
        after = head + "\n".join(block) + "\n"
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(after)
    else:
        after = before
    import difflib
    diff = "".join(difflib.unified_diff(before.splitlines(True), after.splitlines(True),
                                        fromfile=path, tofile=path, n=1))
    return {"path": path, "added": added, "skipped_already_there": skipped, "diff": diff}


# --- what friction cost ----------------------------------------------------------------------------
#
# For each failed tool call: the output tokens spent writing that call (its share of the request that made it),
# plus the next request, which exists only to read the error and recover: its output tokens and the context it
# re-sends (mostly cached). If several results came back together, each failure gets its share. For each
# correction: every request since your previous prompt (an upper bound: part of that work may have been kept).
# Dollars are API-equivalent: each session's own cost per request, or the median across sessions.

def add_waste(s, kind, events=0, req=0.0, out=0.0, ctx=0.0):
    w = s["waste"].setdefault(kind, {"events": 0, "extra_requests": 0.0, "output_tokens": 0.0, "context_tokens": 0.0})
    w["events"] += events
    w["extra_requests"] += req
    w["output_tokens"] += out
    w["context_tokens"] += ctx


def waste_summary(sessions):
    """Waste per kind across sessions, with API-equivalent dollars and its share of all usage."""
    rates = [x["cost_usd"] / x["requests"] for x in sessions if x.get("cost_usd") and x.get("requests")]
    median_rate = sorted(rates)[len(rates) // 2] if rates else None
    kinds = {}
    for x in sessions:
        rate = (x["cost_usd"] / x["requests"]) if x.get("cost_usd") and x.get("requests") else median_rate
        for k, w in (x.get("waste") or {}).items():
            t = kinds.setdefault(k, {"events": 0, "extra_requests": 0.0, "output_tokens": 0.0, "context_tokens": 0.0,
                                     "usd": 0.0})
            for f in ("events", "extra_requests", "output_tokens", "context_tokens"):
                t[f] += w.get(f, 0)
            if rate:
                t["usd"] += rate * w.get("extra_requests", 0)
    all_req = sum(x.get("requests", 0) for x in sessions)
    all_out = sum(x.get("output_tokens", 0) for x in sessions)
    all_ctx = sum(x.get("context_tokens", 0) for x in sessions)
    tot = {f: sum(t[f] for t in kinds.values()) for f in ("events", "extra_requests", "output_tokens",
                                                            "context_tokens", "usd")}
    share = lambda a, b: round(100 * a / b, 1) if b else None
    rnd = lambda d: {k: (round(v, 2) if k == "usd" else round(v) if isinstance(v, float) else v) for k, v in d.items()}
    return {
        "by_kind": {k: rnd(v) for k, v in sorted(kinds.items(), key=lambda kv: -kv[1]["extra_requests"])},
        "total": rnd(tot),
        "share_pct": {"requests": share(tot["extra_requests"], all_req), "output_tokens": share(tot["output_tokens"], all_out),
                      "context_tokens": share(tot["context_tokens"], all_ctx)},
        "usd_per_request_median": round(median_rate, 4) if median_rate else None,
        "all": {"requests": all_req, "output_tokens": all_out, "context_tokens": all_ctx},
    }


# Rule kinds whose problem is a session count rather than an error kind -> the history count that measures it.
COUNTED_SIGNALS = {"corrections": "corrections", "interrupts": "interrupts", "reverted_edits": "reverted_edits",
                   "retry_loops": "retry_loops", "tests_left_failing": "tests_left_failing",
                   "permission_denials": "permission_denials"}

APPLIED_RE = re.compile(r"^##\s+From agent-retro \((\d{4}-\d{2}-\d{2})\)\s*$")


def applied_rules(paths):
    """Lines that /agent-retro:apply added, with the date of their heading and the finding kind they address."""
    out = []
    for where, path in paths.items():
        date = None
        for line in _read(path).splitlines():
            m = APPLIED_RE.match(line.strip())
            if m:
                date = m.group(1)
                continue
            if line.startswith("#"):
                date = None
            elif date and line.lstrip().startswith("- "):
                text = line.strip()[2:].strip()
                kind = next((k for k, tmpl in RULES.items()
                             if _norm(text).startswith(_norm(tmpl.split("{names}")[0])[:40])), "corrections")
                out.append({"where": where, "date": date, "kind": kind, "line": text})
    return out


def rules_effect(hist, scope, cwd, min_after=3):
    """For each applied rule: how often its problem happened per session before and after it was added."""
    key = scope_key(scope)
    entries = [r for r in hist.values() if r.get("scope") == key and r.get("start")]
    out = []
    for rule in applied_rules(rule_targets(cwd)):
        before = [r for r in entries if r["start"][:10] < rule["date"]]
        after = [r for r in entries if r["start"][:10] >= rule["date"]]

        def stats(rs, kind=rule["kind"]):
            if not rs:
                return None
            n = len(rs)
            if kind in COUNTED_SIGNALS:
                # not an error kind: corrections, interrupts, undone edits, retries... live in the session counts
                events = sum((r.get("counts") or {}).get(COUNTED_SIGNALS[kind], 0) for r in rs)
            else:
                events = sum((r.get("error_kinds") or {}).get(kind, 0) for r in rs)
            wasted = sum(((r.get("waste") or {}).get(kind) or {}).get("output_tokens", 0) for r in rs)
            return {"sessions": n, "per_session": round(events / n, 2),
                    "wasted_output_tokens_per_session": round(wasted / n)}

        b, a = stats(before), stats(after)
        if not b or not a or a["sessions"] < min_after:
            verdict = "too early"
        elif a["per_session"] < b["per_session"] * 0.8:
            verdict = "fewer"
        elif a["per_session"] > b["per_session"] * 1.2:
            verdict = "more"
        else:
            verdict = "about the same"
        out.append({**rule, "before": b, "after": a, "verdict": verdict})
    return out


# --- driver ------------------------------------------------------------------------------------

def collect(root, cwd, all_projects, days, session_id, exclude=None):
    """Sessions to score. Without --all-projects, only the work done in `cwd` (or below) counts, wherever the
    session was started; sessions that never touched `cwd` are left out."""
    scope = None if (all_projects or session_id) else norm_dir(cwd)
    needle = json.dumps(scope)[1:-1].lower() if scope else None   # how the folder appears inside a log line
    dirs = [os.path.join(root, d) for d in sorted(os.listdir(root)) if os.path.isdir(os.path.join(root, d))]
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    out = []
    for d in dirs:
        for fn in os.listdir(d):
            if not fn.endswith(".jsonl"):
                continue
            if session_id and not fn.startswith(session_id):
                continue
            if exclude and fn.startswith(exclude):
                continue  # the session that is running /retro right now
            p = os.path.join(d, fn)
            if not session_id and datetime.fromtimestamp(os.path.getmtime(p), timezone.utc) < cutoff:
                continue
            if needle:
                with open(p, encoding="utf-8", errors="replace") as f:
                    if needle not in f.read().lower():
                        continue  # cheap pre-check: this session never worked in the folder
            s = analyze_session(p, scope)
            if s["prompts"] == 0 and (scope is None or s["tool_calls"] == 0 or s["retro_runs"]):
                continue  # nothing to score, or a session that only ran /retro
            s["project"] = os.path.basename(d)
            out.append(s)
    out.sort(key=lambda x: x["start"] or datetime.min.replace(tzinfo=timezone.utc))
    return out


def to_jsonable(s):
    r = dict(s)
    for k in ("tools", "tool_error_by_tool", "error_samples", "error_keys", "error_kind_counts", "models"):
        r[k] = dict(r[k].most_common(8))
    r["error_kind_details"] = {k: dict(v.most_common(5)) for k, v in s["error_kind_details"].items()}
    for k in ("start", "end"):
        r[k] = r[k].isoformat() if r[k] else None
    r["duration_min"] = round((s["end"] - s["start"]).total_seconds() / 60, 1) if s["start"] and s["end"] else None
    return r


def report(sessions, scope=None, hist=None, history_path=None):
    overall = round(sum(x["score"] for x in sessions) / len(sessions)) if sessions else None
    keys = ("prompts", "interrupts", "corrections", "tool_calls", "tool_errors", "permission_denials",
            "user_rejections", "failed_commands", "retry_loops", "input_tokens", "output_tokens", "cache_read_tokens",
            "reverted_edits", "test_runs", "test_runs_failed", "red_to_green", "tests_left_failing")
    totals = {k: sum(x[k] for x in sessions) for k in keys}
    totals["cost_usd"] = round(sum(x["cost_usd"] or 0 for x in sessions), 4)
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "scope": scope or "all projects",
        "overall_score": overall,
        "session_count": len(sessions),
        "totals": totals,
        "findings": findings(sessions) if sessions else [],
        "waste": waste_summary(sessions),
        "sessions": [to_jsonable(x) for x in sessions],
        "history": None if hist is None else {
            "path": history_path,
            "sessions_saved": sum(1 for r in hist.values() if r.get("scope") == scope_key(scope)),
            "weekly": weekly_trend(hist, scope),
        },
    }


def markdown(rep):
    if not rep["sessions"]:
        return f"No sessions did work in {rep['scope']}. Try `--days 30` or `--all-projects`."
    L = [f"# agent-retro — score {rep['overall_score']}/100 over {rep['session_count']} sessions", "",
         "| Session | Score | Prompts | Interrupts | Corrections | Denied | Tool errors | Cost |",
         "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for x in rep["sessions"]:
        name = (x["title"] or x["first_prompt"] or x["session_id"][:8]).replace("|", "/")
        if x.get("partial"):
            name += " (part)"
        cost = f"${x['cost_usd']:.2f}" if x["cost_usd"] is not None else "—"
        L.append(f"| {name} | {x['score']} | {x['prompts']} | {x['interrupts']} | {x['corrections']} | "
                 f"{x['permission_denials']} | {x['tool_errors']} | {cost} |")
        if x.get("score_reasons"):
            L.append(f"| ↳ {'; '.join(x['score_reasons'])} | | | | | | | |")
    h = rep.get("history") or {}
    if rep.get("html_report"):
        L.insert(1, f"HTML report: {rep['html_report']}")
    if len(h.get("weekly") or []) >= 2:
        L += ["", "Weekly average score: " + " → ".join(f"{w['avg_score']} ({w['week'][5:]})" for w in h["weekly"])]
    w = rep.get("waste") or {}
    if (w.get("total") or {}).get("extra_requests"):
        tw, sh = w["total"], w["share_pct"]
        L += ["", f"What friction cost: {tw['extra_requests']} extra requests ({sh['requests']}% of all), "
                  f"{tw['output_tokens']:,} output tokens ({sh['output_tokens']}%), ≈ ${tw['usd']:.2f} API-equivalent."]
    for e in rep.get("rules_effect") or []:
        b, a = e["before"] or {}, e["after"] or {}
        L += [f"- Rule added {e['date']} ({e['kind']}): {b.get('per_session', '—')} → {a.get('per_session', '—')} "
              f"per session — {e['verdict']}"]
    t = rep["totals"]
    if t.get("test_runs"):
        L += ["", f"Tests: {t['test_runs']} runs, {t['red_to_green']} failing → passing, "
                  f"{t['tests_left_failing']} left failing."]
    L += ["", "## Findings", ""]
    for f in rep["findings"]:
        L.append(f"- **{f['issue']}** {f['fix']}")
    if rep.get("history_note"):
        L += ["", f"Note: {rep['history_note']}"]
    return "\n".join(L)


def brief(rep, max_sessions=10, max_findings=5, max_kinds=5):
    """Only what the /retro write-up uses: small enough to put into the conversation. The full report is --format json."""
    sessions = sorted(rep.get("sessions") or [], key=lambda x: x.get("score", 100))
    below = [x for x in sessions if x.get("score", 100) < 100]
    t = rep.get("totals") or {}
    w = rep.get("waste") or {}
    h = rep.get("history") or {}
    out = {
        "scope": rep.get("scope"),
        "overall_score": rep.get("overall_score"),
        "session_count": rep.get("session_count"),
        "sessions": [{
            "title": snippet(x.get("title") or x.get("first_prompt") or x.get("session_id", "")[:8], 60),
            "score": x.get("score"),
            "score_reasons": x.get("score_reasons") or [],
            "prompts": x.get("prompts"),
            "cost_usd": x.get("cost_usd"),
            **({"partial": True} if x.get("partial") else {}),
        } for x in below[:max_sessions]],
        "sessions_not_shown": {"below_100": max(0, len(below) - max_sessions),
                               "clean_100": len(sessions) - len(below)},
        "totals": {k: t.get(k, 0) for k in ("prompts", "tool_calls", "tool_errors", "corrections", "interrupts",
                                            "test_runs", "red_to_green", "tests_left_failing")},
        "findings": [{k: f[k] for k in ("issue", "fix", "examples") if f.get(k)}
                     for f in (rep.get("findings") or [])[:max_findings]],
    }
    if (w.get("total") or {}).get("extra_requests"):
        out["waste"] = {
            "total": {k: w["total"].get(k) for k in ("extra_requests", "output_tokens", "usd")},
            "share_pct": {k: (w.get("share_pct") or {}).get(k) for k in ("requests", "output_tokens")},
            "top": {k: {f: v.get(f) for f in ("events", "extra_requests", "output_tokens", "usd")}
                    for k, v in list((w.get("by_kind") or {}).items())[:max_kinds]},
        }
    if h.get("weekly"):
        out["history"] = {"weekly": [{"week": x["week"], "avg_score": x["avg_score"]} for x in h["weekly"]]}
    if rep.get("rules_effect"):
        out["rules_effect"] = [{
            "date": e["date"], "kind": e["kind"], "line": snippet(e["line"], 80),
            "before": (e.get("before") or {}).get("per_session"), "after": (e.get("after") or {}).get("per_session"),
            "sessions_after": (e.get("after") or {}).get("sessions", 0), "verdict": e["verdict"],
        } for e in rep["rules_effect"]]
    if rep.get("html_report"):
        out["html_report"] = rep["html_report"]
    if rep.get("history_note"):
        out["history_note"] = rep["history_note"]
    return out


def write_html(rep, path):
    """Write the HTML report next to this script's module and return its absolute path."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import report_html
    path = os.path.abspath(os.path.expanduser(path))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(report_html.render(rep, KIND_LABELS))
    return path


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--cwd", default=os.getcwd(), help="score only the work done in this folder or below, wherever the session started (default: current)")
    ap.add_argument("--all-projects", action="store_true", help="score sessions from every project")
    ap.add_argument("--days", type=int, default=7, help="only sessions active in the last N days (default 7)")
    ap.add_argument("--session", help="score one session by id (prefix ok)")
    ap.add_argument("--format", choices=("md", "json", "brief"), default="md",
                    help="md: readable summary; json: the full report; brief: the compact JSON /retro reads")
    ap.add_argument("--include-current", action="store_true",
                    help="also score the session running this command (skipped by default)")
    ap.add_argument("--root", default=os.path.join(os.path.expanduser("~"), ".claude", "projects"),
                    help="Claude Code projects log folder")
    ap.add_argument("--history-file", default=default_history_path(),
                    help="where scored-session summaries are kept (default ~/.claude/agent-retro/history.jsonl)")
    ap.add_argument("--no-history", action="store_true", help="don't read or update the history file")
    ap.add_argument("--forget", action="store_true", help="delete the history file and exit")
    ap.add_argument("--html", nargs="?", const=os.path.join(os.path.expanduser("~"), ".claude", "agent-retro", "report.html"),
                    metavar="PATH", help="also write a self-contained HTML report (default ~/.claude/agent-retro/report.html)")
    ap.add_argument("--open", action="store_true", help="open the HTML report in your browser (implies --html)")
    ap.add_argument("--proposals", action="store_true",
                    help="print numbered CLAUDE.md lines for the top findings and save them for --write-rules")
    ap.add_argument("--write-rules", choices=("project", "user"),
                    help="append chosen proposals to this project's CLAUDE.md or your ~/.claude/CLAUDE.md")
    ap.add_argument("--id", type=int, action="append", default=[], help="proposal number to write (repeatable)")
    ap.add_argument("--text", action="append", default=[], help="a line of your own to write (repeatable)")
    a = ap.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    snapshot = os.path.join(os.path.dirname(a.history_file), "proposals.json")
    if a.write_rules:
        try:
            with open(snapshot, encoding="utf-8") as f:
                snap = json.load(f)
        except OSError:
            if a.id or not a.text:
                print("No proposals saved yet; run with --proposals first, or give the lines with --text.",
                      file=sys.stderr)
                return 1
            snap = {"proposals": [], "targets": rule_targets(a.cwd)}   # --text needs no saved list
        by_id = {p["id"]: p for p in snap["proposals"]}
        missing = [i for i in a.id if i not in by_id or not by_id[i]["line"]]
        if missing:
            print(f"Unknown proposal number(s) or no line to write: {missing}", file=sys.stderr)
            return 1
        lines = [by_id[i]["line"] for i in a.id] + a.text
        print(json.dumps(write_rules(snap["targets"][a.write_rules], lines), indent=2))
        return 0
    if a.forget:
        try:
            os.remove(a.history_file)
            print(f"Deleted {a.history_file}")
        except FileNotFoundError:
            print(f"No history at {a.history_file}")
        return 0
    if not os.path.isdir(a.root):
        print(f"No Claude Code logs found at {a.root}", file=sys.stderr)
        return 1
    current = None if (a.include_current or a.session) else os.environ.get("CLAUDE_CODE_SESSION_ID")
    scope = None if (a.all_projects or a.session) else native_path(a.cwd)
    sessions = collect(a.root, a.cwd, a.all_projects, a.days, a.session, exclude=current)
    hist, history_note = None, None
    if not a.no_history:
        try:
            hist = save_history(a.history_file, sessions, scope)
        except OSError as e:
            hist = merge_history(a.history_file, sessions, scope)
            history_note = (f"History couldn't be saved to {a.history_file} ({e.strerror or e}). This report is "
                            "complete, but this run won't count toward later trends or before/after.")
    rep = report(sessions, scope, hist, None if a.no_history else a.history_file)
    if history_note:
        rep["history_note"] = history_note
    rep["rules_effect"] = rules_effect(hist, scope, a.cwd) if hist is not None else []
    if a.proposals:
        props = proposals(rep, a.cwd)
        try:
            os.makedirs(os.path.dirname(snapshot) or ".", exist_ok=True)
            with open(snapshot, "w", encoding="utf-8") as f:
                json.dump(props, f, indent=2)
        except OSError as e:
            props["note"] = (f"The numbered list couldn't be saved to {snapshot} ({e.strerror or e}), so --id won't "
                             "work this time: pass the chosen lines with --text instead.")
        print(json.dumps(props, indent=2))
        return 0
    if a.open and not a.html:
        a.html = os.path.join(os.path.expanduser("~"), ".claude", "agent-retro", "report.html")
    if a.html:
        rep["html_report"] = write_html(rep, a.html)
        if a.open:
            import webbrowser
            webbrowser.open(pathlib.Path(rep["html_report"]).as_uri())
    if a.format == "json":
        print(json.dumps(rep, indent=2))
    elif a.format == "brief":
        print(json.dumps(brief(rep), separators=(",", ":"), ensure_ascii=False))
    else:
        print(markdown(rep))
    return 0


if __name__ == "__main__":
    sys.exit(main())
