# agent-retro

Session report cards for Claude Code. `/agent-retro:retro` reads your local session logs and scores how the agent actually performed — not just what it cost — then suggests concrete fixes.

> Status: early development (v0.1.0). Scoring is tuned on one user's sessions so far.

Everything runs locally: a stdlib-only Python script reads `~/.claude/projects/*/*.jsonl`. No account, no backend, nothing leaves your machine.

## How it works

<img alt="agent-retro architecture: on your machine, the /agent-retro:retro command reads Claude Code session logs and passes them through five steps in order: parse, signals, score, findings, report. The four plugin files on the left define the command." src="docs/images/architecture-dark.png">

Everything happens on your machine. `/agent-retro:retro` runs `scripts/retro.py` over the Claude Code session logs in `~/.claude/projects/` (one JSONL file per session, read-only), then Claude writes the retrospective from its output.

1. **Parse** — separate the prompts you typed from text Claude Code injects (compaction summaries, skill loads, task notifications); pair each tool call with its result; count tokens once per message. The session running `/retro` is skipped.
2. **Signals** — count the friction you felt (corrections, interrupts, rejected tool calls) and the friction the agent hit (permission denials, tool errors, repeated errors, retries, failed commands).
3. **Score** — turn the signals into a 0–100 score with reasons; see [How the score works](#how-the-score-works).
4. **Findings** — look for patterns across sessions and attach a concrete fix to each: a CLAUDE.md line, a permission rule, a habit.
5. **Report** — the overall score, the lowest-scoring sessions with their reasons, and the top three fixes.

The plugin is four files: `marketplace.json` (so it can be installed from this repo), `plugin.json`, `commands/retro.md` (the command) and `scripts/retro.py` (the analyzer, Python standard library only).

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
| Tokens & cost | per-message usage (deduplicated) and Claude Code's own cost record |

Each session gets a 0–100 score; findings across sessions come with a suggested fix (a CLAUDE.md line, a permission rule, a habit to change).

## How the score works

- **Your friction costs the most.** Corrections, interrupts and rejected tool calls are measured per prompt.
- **Errors the agent recovered from on its own cost less.** Permission denials, tool errors and retries are measured per tool call; the same error repeated costs more than different one-off errors.
- **Small sessions are smoothed.** A couple of hiccups in a 2-prompt session don't sink it; a long session with dozens of problems still does.
- **Every score shows its reasons**, e.g. `-19: 18 tool errors; -13: 2 corrections`. The points listed add up to what the session lost.
- **The session running `/retro` is skipped**, so it doesn't score itself (`--include-current` to keep it).

Weights are tuned on real sessions so a typical one lands around 75–85; a clean session is 100.

<img alt="Slope chart of 22 real sessions: v0.1 scores bunch between 70 and 100; v2 spreads them from 53 to 100, ranking a long session with 27 errors and 2 corrections lowest" src="docs/images/score-v2-dark.png">

## Install

```
/plugin marketplace add hvp004/agent-retro
/plugin install agent-retro@agent-retro
```

## Use

```
/agent-retro:retro                   # this project, last 7 days
/agent-retro:retro --days 30
/agent-retro:retro --all-projects
/agent-retro:retro --session <id>
```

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

- HTML report with week-over-week trends
- Detect edits that were later reverted, and red → green test runs
- Golden-task regression evals (`/retro eval`)
- Per-skill and per-MCP-tool usefulness

## License

MIT
