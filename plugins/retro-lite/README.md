![Retro Lite icon](.claude-plugin/icon.png)

# Retro Lite

Find the mistakes your coding agent keeps repeating, and turn them into CLAUDE.md rules you pick.

Retro Lite looks at your most recent Claude Code sessions and counts the problems that waste the most time: shell scripts that won't parse, tools that aren't installed, edits to files that changed underneath the agent, Python crashes, blocked websites, missing paths, and the times you had to interrupt or correct the agent. It then proposes one-line CLAUDE.md rules for the problems that keep coming back. You tick the ones you want, and only those are added.

## Install

```
/plugin marketplace add hvp004/agent-retro
/plugin install retro-lite@agent-retro
```

## Use

```
/retro-lite:retro          # the 20 most recent sessions
/retro-lite:retro 50       # the 50 most recent
```

## What it reads, writes and sends

- **Instructions only.** Retro Lite contains no code. Claude uses its own Glob, Grep and Read tools.
- **Reads** your Claude Code session logs in `~/.claude/projects/`, counting matches rather than loading whole logs, and your `CLAUDE.md` files.
- **Writes** CLAUDE.md lines only when you tick them, and Claude Code asks your permission before the edit.
- **Sends** nothing anywhere. The counts and short snippets become part of your Claude conversation, like anything else you ask Claude.

Works in Claude Code, where the session logs live.

## Want scores, costs and trends?

The full version, **Retro** (`agent-retro`), adds a 0–100 score per session with reasons, what friction cost in requests and tokens, weekly trends, before/after tracking for every rule you add, and an HTML report: https://github.com/hvp004/agent-retro
