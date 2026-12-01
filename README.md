# agent-retro

Session report cards and retrospectives for Claude Code — a local-first plugin.

> Status: early development. Not installable yet.

## What it will do

`/retro` reads your local Claude Code session logs and scores how the agent actually performed — not just what it cost:

- **Friction** — how often you corrected or interrupted the agent, permission denials
- **Churn** — edits later reverted, repeated failed commands, retry loops
- **Outcomes** — tests that went red → green, whether the task was finished
- **Trends** — week-over-week scores, plus concrete fixes (e.g. "your CLAUDE.md never names the test command; the agent guessed wrong 9 times")

Everything runs locally. No account, no backend, no telemetry leaves your machine.

## Install (once published)

```
/plugin marketplace add hvp004/agent-retro
/plugin install agent-retro@agent-retro
```

## License

MIT
