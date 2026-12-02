# How agent-retro works

The details behind the [README](../README.md): how sessions are read, which signals are counted, how errors are classified, how the score is computed, and what the history file keeps. For how waste and before/after are measured, see [MEASUREMENT.md](MEASUREMENT.md).

## The pipeline

```mermaid
flowchart TB
  subgraph machine["Your machine"]
    direction TB
    logs["Claude Code session logs"] --> cmd(["/agent-retro:retro"])
    files["Plugin files<br/>marketplace.json · plugin.json<br/>commands: retro.md · apply.md<br/>scripts: retro.py · report_html.py"] --- cmd
    cmd --> parse["1 Parse this folder"] --> signals["2 Signals"] --> score["3 Score"] --> findings["4 Findings by error kind"] --> report["5 Report"]
    score --> history[("History file")] --> report
    findings --> apply(["/agent-retro:apply"]) --> claudemd["CLAUDE.md"]
    claudemd -.-> report
  end
```

`/agent-retro:retro` runs `scripts/retro.py` over the logs in `~/.claude/projects/` (one JSONL file per session, read-only). Claude then writes the retrospective from its JSON output.

1. **Parse.** Keep only the work done in the current folder or below, wherever the session started. Every log line records the folder Claude was working in, so a session started in your home folder still counts for the project it moved into. A session that moved on counts only for its part here. Then:
   - separate the prompts you typed from text Claude Code injects (compaction summaries, skill loads, task notifications)
   - pair each tool call with its result
   - count tokens once per message

   The session running `/retro` is skipped.
2. **Signals.** Count three groups:
   - the friction you felt: corrections, interrupts, rejected tool calls
   - the friction the agent hit: permission denials, tool errors, repeated errors, retries, failed commands
   - how the work went: edits it later undid, and test suites fixed or left failing
3. **Score.** Turn the signals into a 0–100 score, with the reasons for every point lost.
4. **Findings.** Sort every tool error into a kind, look for patterns across sessions, and attach a concrete fix to each, naming the specifics (which tool is missing, which site is blocked).
5. **Report.** The overall score, weekly trend, lowest-scoring sessions, what friction cost, test progress and the top fixes. Optionally also an HTML page.

`/agent-retro:apply` turns findings into CLAUDE.md lines you pick. The report then reads those files back to compare before and after.

## Signals

| Signal | How it's detected |
|---|---|
| Interrupts | `[Request interrupted by user]` markers |
| Corrections | your prompts that open with push-back ("no", "don't", "instead", "why did you"…) |
| Permission denials | tool calls blocked by permission rules or safety checks |
| Rejections | tool calls you declined |
| Tool errors | `is_error` tool results, per tool |
| Failed commands | shell results with a non-zero exit code |
| Retry loops | the same failing call repeated verbatim |
| Undone edits | an edit that puts back exactly what an earlier edit replaced, or `git restore` / `git checkout -- <file>` |
| Test runs | pytest, unittest, npm/yarn/pnpm test, jest, vitest, go/cargo/dotnet test…, judged pass or fail from their output (the last verdict printed wins), so failures hidden behind `\| tail` still count |
| Failing → passing | a test suite that failed and later passed: a good sign. Failing test runs are not counted as tool errors. |
| Left failing | a test suite whose last run in the session failed |
| Tokens & cost | per-message usage (deduplicated) and Claude Code's own cost record |

## Error kinds

Every tool error is sorted into one kind, except permission denials and calls you rejected. Recurring kinds become findings. On the author's real logs, 96–97% of errors land in a named kind, depending on the period.

| Kind | Looks like | Suggested fix |
|---|---|---|
| Shell quoting or syntax broke | `unexpected EOF while looking for matching '` | Write multi-line scripts to a file and run the file |
| Edit didn't match the file | `File has been modified since read`, `String to replace not found` | Re-read right before editing; copy the exact text |
| Missing tool or package | `node: command not found`, `No module named 'PIL'` | Install it, or tell the agent what to use instead (names the tools) |
| Website blocked | `not accessible to our user agent: ['reddit.com']` | Tell the agent not to search that site (names the sites) |
| File or folder not found | `No such file or directory`, `Cannot find path` | List the folder first; pick one path style on Windows |
| Python script crashed | `Traceback (most recent call last)`, `SyntaxError` | Run Python from a file; check inputs first (names the exceptions) |
| Wrong command arguments | `accepts 1 arg(s), received 3` | Check `--help` before using new flags |
| Command blocked before it ran | `Blocked: sleep 45 followed by …` | Split compound commands; don't sleep-poll |

Anything else counts as *other*, and only becomes a finding if it happens five or more times.

## The score

`score = 100 · e^(−friction)`

- **Your friction costs the most.** Corrections, interrupts and rejected tool calls are measured per prompt.
- **Errors the agent recovered from on its own cost less.** Permission denials, tool errors and retries are measured per tool call. The same error repeated costs more than several different one-off errors.
- **Small sessions are smoothed.** Priors keep a couple of hiccups in a 2-prompt session from sinking it, while a long session with dozens of problems still scores low.
- **Every score shows its reasons,** e.g. `-19: 18 tool errors; -13: 2 corrections`. The points listed add up to what the session lost.
- **The session running `/retro` is skipped,** so it doesn't score itself (`--include-current` keeps it).

The weights were tuned on real sessions so a typical one lands around 75–85; a clean session scores 100. The first version bunched every session between 70 and 100. The current one spreads them out and ranks long, rough sessions lowest:

<img alt="Slope chart of 22 real sessions: the first version's scores bunch between 70 and 100; the current version spreads them from 53 to 100, ranking a long session with 27 errors and 2 corrections lowest" src="images/score-v2-dark.png">

## History

Claude Code deletes old session logs, after about 30 days by default. So each run keeps a short summary of every session it scores in `~/.claude/agent-retro/history.jsonl`: one JSON line per session and folder. Scoring a session again replaces its line.

- **Stored:** session id, folder scored, start and end time, score and score reasons, counts (prompts, corrections, interrupts, tool calls and errors, denials, retries, undone edits, test runs and fixes, requests, tokens), error-kind counts, waste per kind, cost, and whether the session was only partly in the folder.
- **Never stored:** prompt text, session titles, error messages, file contents or file paths.

The report uses history for the weekly trend and for the before/after comparison of applied rules. `--no-history` skips it for a run, and `--forget` deletes it.

## Partial sessions

A session that only partly happened in the current folder is marked *(part)*. Only that part is scored, and its cost is left blank, because Claude Code records cost for whole sessions only.
