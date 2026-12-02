![Retro icon](.claude-plugin/icon.png)

# Retro

Find the mistakes your coding agent keeps repeating, see what they cost, and turn them into CLAUDE.md rules you pick.

Retro reads your local Claude Code session logs and scores each session from 0 to 100, with the reasons behind every point lost. It sorts recurring problems into kinds, such as shell scripts that won't parse, tools that aren't installed or edits that no longer match the file, and attaches a specific fix to each. It also shows what that friction cost in extra requests, tokens and API-equivalent dollars, and the weekly trend.

## Install

```
/plugin marketplace add hvp004/agent-retro
/plugin install agent-retro@agent-retro
```

## Commands

- `/agent-retro:retro` scores the work done in the current folder over the last 7 days and writes a short retrospective. It never edits anything. Add `--all-projects`, `--days 30` or `--html` (a self-contained report page).
- `/agent-retro:apply` proposes up to four one-line CLAUDE.md rules for the top problems. You tick the ones you want and choose this project or every project. Only those lines are added, and the change is shown. Later reports compare each problem before and after its rule was added.

## What it runs, reads, writes and sends

- **Runs** a Python script (`scripts/retro.py`, standard library only) on your machine.
- **Reads** Claude Code's session logs in `~/.claude/projects/` (read-only) and your `CLAUDE.md` files.
- **Writes** a history of numbers per session to `~/.claude/agent-retro/` (never prompt text, titles, error messages or paths). It writes a report page only with `--html`, and CLAUDE.md lines only when you tick them.
- **Sends** nothing. No network calls, no telemetry. Permission findings are listed for you to review, never auto-allowed.

Works in Claude Code, where the session logs live. Requires Python 3.8 or newer.

Full documentation, screenshots and measured results: https://github.com/hvp004/agent-retro
