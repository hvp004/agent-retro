<img src="plugins/agent-retro/.claude-plugin/icon.png" alt="" width="72" align="right">

# agent-retro

**Session report cards for Claude Code.** Find the mistakes your agent keeps repeating, see what they cost, and turn them into CLAUDE.md rules you pick.

[![License: MIT](https://img.shields.io/badge/license-MIT-blue)](LICENSE)
![Version 0.2.0](https://img.shields.io/badge/version-0.2.0-blue)
![Python standard library only](https://img.shields.io/badge/python-stdlib%20only-3776AB?logo=python&logoColor=white)
![No network](https://img.shields.io/badge/network-none-success)
![Claude Code plugin](https://img.shields.io/badge/Claude%20Code-plugin-D97757)

- **`/agent-retro:retro`** reads your local session logs and scores how the agent actually performed. You get the reasons behind each score, what the friction cost in requests and tokens, the weekly trend, and concrete fixes.
- **`/agent-retro:apply`** turns those fixes into one-line CLAUDE.md instructions. You tick the ones you want, and later reports show whether each one helped.

Everything runs on your machine: a Python script with no dependencies reads `~/.claude/projects/*/*.jsonl`. No account, no backend, nothing sent anywhere. See [Privacy](#privacy).

## How it works

```mermaid
flowchart TB
  subgraph machine["Your machine"]
    direction TB
    logs["Claude Code session logs"] --> cmd(["/agent-retro:retro"])
    files["Plugin files<br/>marketplace.json · plugin.json<br/>commands: retro.md · apply.md<br/>scripts: retro.py · report_html.py"] --- cmd
    cmd --> parse["1 Parse this folder"] --> signals["2 Signals"] --> score["3 Score"] --> findings["4 Findings by error kind"] --> report["5 Report"]
    score --> history[("History file")] --> report
    findings --> apply(["/agent-retro:apply"]) --> claudemd["CLAUDE.md"]
  end
```

Everything happens on your machine. `/agent-retro:retro` runs `scripts/retro.py` over the Claude Code session logs in `~/.claude/projects/` (one JSONL file per session, read-only), then Claude writes the retrospective from its output.

1. **Parse** — keep only the work done in the current folder (or below), wherever the session was started: every log line records the folder Claude was working in, so a session started in your home folder still counts for the project it moved into, and a session that moved on counts only for its part here. Then separate the prompts you typed from text Claude Code injects (compaction summaries, skill loads, task notifications); pair each tool call with its result; count tokens once per message. The session running `/retro` is skipped.
2. **Signals** — count the friction you felt (corrections, interrupts, rejected tool calls), the friction the agent hit (permission denials, tool errors, repeated errors, retries, failed commands), and how the work went: edits the agent later undid, and test runs — which suites were fixed (failing → passing) and which were left failing.
3. **Score** — turn the signals into a 0–100 score with reasons; see [How the score works](#how-the-score-works).
4. **Findings** — sort every tool error into a kind (table below), look for patterns across sessions, and attach a concrete fix to each: a CLAUDE.md line, a permission rule, a habit. Fixes name the specifics: which tool is missing, which site is blocked, which Python error keeps coming back.
5. **Report** — the overall score, the weekly trend, the lowest-scoring sessions with their reasons, and the top three fixes.

Each run also saves a one-line summary per scored session to a local **history file**, so scores outlive Claude Code's log cleanup and the report can show a trend. See [History](#history).

A second command, **`/agent-retro:apply`**, turns findings into CLAUDE.md lines you pick; see [Apply fixes](#apply-fixes). `/agent-retro:retro` itself never edits anything.

The plugin is a handful of files: `marketplace.json` (so it can be installed from this repo), `plugin.json`, `commands/retro.md` and `commands/apply.md` (the two commands), and `scripts/retro.py` with `scripts/report_html.py` (the analyzer and the HTML page, Python standard library only).

## What it measures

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
| Test runs | pytest, unittest, npm/yarn/pnpm test, jest, vitest, go/cargo/dotnet test…, judged pass or fail from their output (the last verdict printed wins), so failures hidden behind `| tail` still count |
| Failing → passing | a test suite that failed and later passed — a good sign; failing test runs are not counted as tool errors |
| Left failing | a test suite whose last run in the session failed |
| Tokens & cost | per-message usage (deduplicated) and Claude Code's own cost record |

Each session gets a 0–100 score; findings across sessions come with a suggested fix (a CLAUDE.md line, a permission rule, a habit to change).

## Error kinds

Every tool error (other than permission denials and calls you rejected) is sorted into one kind. Recurring kinds become findings.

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

Anything else counts as *other*; it only becomes a finding if it happens five or more times.

## How the score works

- **Your friction costs the most.** Corrections, interrupts and rejected tool calls are measured per prompt.
- **Errors the agent recovered from on its own cost less.** Permission denials, tool errors and retries are measured per tool call; the same error repeated costs more than different one-off errors.
- **Small sessions are smoothed.** A couple of hiccups in a 2-prompt session don't sink it; a long session with dozens of problems still does.
- **Every score shows its reasons**, e.g. `-19: 18 tool errors; -13: 2 corrections`. The points listed add up to what the session lost.
- **The session running `/retro` is skipped**, so it doesn't score itself (`--include-current` to keep it).

Weights are tuned on real sessions so a typical one lands around 75–85; a clean session is 100.

<img alt="Slope chart of 22 real sessions: v0.1 scores bunch between 70 and 100; v2 spreads them from 53 to 100, ranking a long session with 27 errors and 2 corrections lowest" src="docs/images/score-v2-dark.png">

## Apply fixes

`/agent-retro:apply` turns the top findings into one-line instructions for CLAUDE.md and asks which to keep:

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/apply-flow-dark.png">
  <img alt="Illustration of /agent-retro:apply with demo data, in three panels. 1: Claude asks which lines to add to CLAUDE.md, with four checkbox options; three are ticked (Python from files, Missing tools, Scripts in files) and one is not (Keep endpoints). 2: Claude asks where they should go; This project is selected over Just me, every project. 3: the result, a diff adding a From agent-retro heading and the three ticked lines to the project's CLAUDE.md." src="docs/images/apply-flow-light.png">
</picture>

*Illustration with demo data.*

1. **Claude asks.** A checkbox dialog lists up to four proposed lines, each with the finding it fixes. Lines that are already in the file aren't offered. For your corrections, Claude drafts the line from your own examples.
2. **You pick** the lines, and where they go: this project's `CLAUDE.md`, or your personal `~/.claude/CLAUDE.md` for every project. You can also type your own wording.
3. **Only the ticked lines are added**, under a dated `## From agent-retro` heading, and Claude shows the diff. Nothing else in the file changes, and a line that's already there is skipped.

Permission findings are never turned into allow rules: blocked calls usually come from safety checks, so they're listed for you to review instead. In a non-interactive run (`claude -p`), `apply` only prints the proposals and the command to add them, and changes nothing.

## What friction costs, and whether fixes help

Every report says what the friction cost: the extra requests spent recovering from failed calls, the tokens they used, and API-equivalent dollars, per problem and as a share of all usage. After you add rules with `/agent-retro:apply`, it compares how often each rule's problem happened per session **before and after** the rule was added: fewer, about the same, more, or too early to tell.

In the author's own 24 sessions over two weeks, friction took **4.1% of requests and 7.7% of output tokens (≈ $7.33 API-equivalent)**. Shell-quoting breaks were the most expensive per incident. [docs/MEASUREMENT.md](docs/MEASUREMENT.md) explains exactly what is counted and shows the full numbers.

## HTML report

`--html` also writes the report as one self-contained page, `~/.claude/agent-retro/report.html` by default (or `--html <path>`): overall score and change since last week, the weekly trend from [history](#history), the lowest-scoring sessions with their reasons, findings with a copy button for each fix, tool errors by kind, and test progress. Add `--open` to open it in your browser.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/html-report-dark.png">
  <img alt="agent-retro HTML report (demo data): tiles for overall score 82/100 up 3 on the week before, 12 sessions, 4 corrections and 32 tool errors; a line chart of the weekly average score rising from 71 to 82 over seven weeks; a table of the lowest-scoring sessions with reason chips such as -18: 14 tool errors; and findings, each with a Copy button for its fix." src="docs/images/html-report-light.png">
</picture>

*Demo data.* The page is built by the Python script itself: charts are inline SVG, and nothing is loaded from the internet (no CDN, fonts or tracking), so it works offline. It shows session titles and short snippets of your prompts, which is why it's only written to your machine. Primer colours; dark by default, with a light/dark switch it remembers.

## History

Claude Code deletes old session logs (after about 30 days by default), so each run keeps a short summary of every session it scores in `~/.claude/agent-retro/history.jsonl`. That's one JSON line per session and folder; scoring a session again replaces its line.

**What's stored:** session id, folder scored, start and end time, score and score reasons, counts (prompts, corrections, interrupts, tool calls and errors, denials, retries, undone edits, test runs and fixes, tokens), error-kind counts, cost, and whether the session was only partly in the folder.

**What's never stored:** prompt text, session titles, error messages, file contents or file paths.

The report uses it for the weekly average score. The file stays on your machine; `--no-history` skips it for a run and `--forget` deletes it.

## Privacy

| | |
|---|---|
| **Reads** | Claude Code's own session logs in `~/.claude/projects/`, read-only, and the `CLAUDE.md` files it may add rules to. |
| **Writes** | `~/.claude/agent-retro/history.jsonl` (numbers per session: scores, counts, error kinds, cost — never prompt text, titles, error messages or paths), `proposals.json` next to it, `report.html` only with `--html`, and CLAUDE.md lines only when you tick them in `/agent-retro:apply`. |
| **Sends** | Nothing. No network calls, no telemetry, no CDN. The HTML report loads nothing from the internet. |
| **Your control** | `--no-history` skips the history file for a run; `--forget` deletes it; delete `~/.claude/agent-retro/` to remove everything. |

The `/retro` and `/apply` commands run inside your Claude Code session, so their output (session titles, short snippets of your prompts) is part of that conversation, like anything else you ask Claude.

## Install

```
/plugin marketplace add hvp004/agent-retro
/plugin install agent-retro@agent-retro
```

## Use

```
/agent-retro:retro                   # work done in this folder, last 7 days
/agent-retro:retro --days 30
/agent-retro:retro --all-projects     # every session, whole
/agent-retro:retro --session <id>
/agent-retro:retro --no-history         # don't read or update the history file
/agent-retro:retro --forget           # delete the history file
/agent-retro:retro --html             # also write the HTML report
/agent-retro:retro --html --open      # …and open it in your browser
/agent-retro:apply                   # pick findings to add to CLAUDE.md
```

A session that only partly happened in this folder is marked *(part)*: only that part is scored, and its cost is left blank because Claude Code records cost for whole sessions only.

Or run the script directly:

```
python3 plugins/agent-retro/scripts/retro.py --all-projects --days 14
python3 plugins/agent-retro/scripts/retro.py --format json
```

## Develop

```
python3 -m unittest discover -s tests
claude plugin validate . --strict
claude plugin validate ./plugins/agent-retro --strict
```

## Roadmap

- Golden-task regression evals (`/retro eval`)
- Per-skill and per-MCP-tool usefulness

## License

MIT
