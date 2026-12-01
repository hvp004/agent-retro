# agent-retro

Session report cards for Claude Code. `/agent-retro:retro` reads your local session logs and scores how the agent actually performed — not just what it cost — then suggests concrete fixes.

> Status: early development (v0.1.0). Scoring weights are not calibrated yet.

Everything runs locally: a stdlib-only Python script reads `~/.claude/projects/*/*.jsonl`. No account, no backend, nothing leaves your machine.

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
