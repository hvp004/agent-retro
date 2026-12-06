---
description: Turn agent-retro findings into CLAUDE.md lines — tick the ones you want, and only those are added
argument-hint: "[--days N] [--all-projects]"
allowed-tools: Bash(python3:*), Bash(python:*), AskUserQuestion
---

## Proposals

!`python3 "${CLAUDE_PLUGIN_ROOT}/scripts/retro.py" --proposals $ARGUMENTS || python "${CLAUDE_PLUGIN_ROOT}/scripts/retro.py" --proposals $ARGUMENTS`

## Your task

The JSON above lists numbered `proposals`: CLAUDE.md lines that address the user's recurring friction, plus `targets` (the two files they can go to) and `manual_review` (findings that are deliberately not turned into lines). Do not run the analyzer again and do not edit any file yourself.

1. If there are no proposals, say so in one line, mention any `manual_review` items, and stop.
2. Pick the first four proposals whose `already_in` is empty. For one with `needs_wording: true` (your corrections), draft a single short rule (at most 25 words) for the most common theme in its `examples` — plain text, no quotes or backticks — and use that as its line.
3. Ask with **one** AskUserQuestion call holding two questions:
   - **"Which lines should be added to CLAUDE.md?"** — `multiSelect: true`, header "Lines", one option per proposal. Label: 2–5 words naming that line's habit (e.g. "Python from files", "Scripts in files", "Missing tools"). Description: the exact line, then " — " and the finding it fixes.
   - **"Where should they go?"** — single choice, header "Target". First option "This project (Recommended)" with the `targets.project` path as its description; second option "Just me, every project" with the `targets.user` path.
4. If nothing was ticked, say nothing was changed and stop.
5. Write the ticked lines with one command — proposal numbers via `--id`, and any drafted or typed ("Other") lines via `--text` in plain text with no quotes or backticks inside:

   ```
   python3 "${CLAUDE_PLUGIN_ROOT}/scripts/retro.py" --write-rules project --id 1 --id 4 --text "A drafted rule"
   ```

   Use `--write-rules user` when they chose "Just me". Fall back to `python` if `python3` is not found. If the JSON has a `note` (the numbered list couldn't be saved), pass every ticked line with `--text` instead of `--id`, and say why in one line.
6. Show the `diff` from the output in a ```diff block, say which file changed, and list anything in `skipped_already_there`. Then mention `manual_review` items in one line each.

If you can't ask questions (a non-interactive run), print the proposed lines with their numbers and the command to add them, and change nothing.
