---
description: Score recent Claude Code sessions for this project — friction, churn, tool errors, cost — and suggest fixes
argument-hint: "[--days N] [--all-projects] [--session ID]"
allowed-tools: Bash(python3:*), Bash(python:*)
---

Run the agent-retro analyzer on the local session logs and turn its output into a short retrospective.

1. Run this (try `python3`, fall back to `python` if it is not found), passing through any arguments the user gave:

   ```
   python3 "${CLAUDE_PLUGIN_ROOT}/scripts/retro.py" --cwd "$PWD" --format json $ARGUMENTS
   ```

2. From the JSON, write the retrospective for the user:
   - One line with the overall score (0–100) and the number of sessions analysed.
   - A small table of the sessions (title or first prompt, score, interrupts, corrections, permission denials, tool errors, cost).
   - The top 3 `findings`, each with its concrete suggested fix. Prefer fixes the user can apply right away (a line to add to CLAUDE.md, a permission rule, a tool to stop using).
   - If `sessions` is empty, say no sessions matched and suggest `--days 30` or `--all-projects`.

Keep it brief. Do not paste the raw JSON. Do not quote the user's prompts beyond the short snippets the analyzer already provides.
