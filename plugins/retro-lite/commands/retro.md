---
description: Find the mistakes your coding agent keeps repeating in recent Claude Code sessions, and turn them into rules you pick
argument-hint: "[number of recent sessions, default 20]"
allowed-tools: Read, Grep, Glob
---

Review the user's recent Claude Code sessions for mistakes that keep repeating, then offer rules that would prevent them. Use only the Glob, Grep and Read tools to look at the logs, never a shell. Count with Grep; don't read whole log files into the conversation.

## 1. Find the sessions

The session logs are JSONL files in the `projects` folder inside the user's Claude Code folder: `~/.claude/projects/<project>/<session>.jsonl` (on Windows, `C:\Users\<name>\.claude\projects\…`). Only look inside that `projects` folder, never elsewhere under `.claude`.

Use Glob with pattern `*/*.jsonl` in that folder. That leaves out the deeper `subagents` folders, which hold helper agents, not sessions. Glob sorts by modification time, but the direction varies and is often oldest first, so compare the first and the last file listed: for each, run Grep with the pattern `"timestamp":"[^"]+"(?:,"(?:uuid|parentUuid|userType|entrypoint|cwd|sessionId|version|gitBranch|slug)":"[^"]*")*\}$` and `output_mode: "count"`, then again with `output_mode: "content"`, `-o: true`, `offset: count-1` and `head_limit: 1`. That gives the time of the file's last record; the later one is at the newest end of the list. If Glob says its list was cut short, run it once per project folder instead and compare the newest files the same way. Keep the newest N sessions, where N is the number the user gave with the command, or 20 if they gave none. Skip the session you're running in, if you can tell which it is.

## 2. Count each problem

For each pattern below, run Grep on the `projects` folder with `glob: "*.jsonl"`, `output_mode: "count"`, and the pattern exactly as written. Grep reports a count per file; add up only the counts for the session files you kept, and note how many of those sessions had at least one. The patterns only match real tool results and your typed prompts, not text that merely quotes an error.

| Problem | Grep pattern |
|---|---|
| Tool errors (all) | `^\{"parentUuid".*"type":"user".*"tool_result".*"is_error":true` |
| Shell quoting broke | `^\{"parentUuid".*"type":"user".*"tool_result".*(?:unexpected EOF while looking for matching\|syntax error near unexpected token\|ParserError).*"is_error":true` |
| Missing tool or package | `^\{"parentUuid".*"type":"user".*"tool_result".*(?:command not found\|is not recognized as the name of a cmdlet\|is not installed\|No module named).*"is_error":true` |
| Edit didn't match the file | `^\{"parentUuid".*"type":"user".*"tool_result".*(?:File has been modified since read\|String to replace not found).*"is_error":true` |
| Python script crashed | `^\{"parentUuid".*"type":"user".*"tool_result".*Traceback \(most recent call last\).*"is_error":true` |
| Website blocked | `^\{"parentUuid".*"type":"user".*"tool_result".*not accessible to our user agent.*"is_error":true` |
| File or folder not found | `^\{"parentUuid".*"type":"user".*"tool_result".*(?:No such file or directory\|Cannot find path).*"is_error":true` |
| You interrupted | `^\{"parentUuid".*"type":"user".*"text":"\[Request interrupted by user` |
| You corrected the agent | `^\{"parentUuid".*"type":"user","message":\{"role":"user","content":(?:"\|\[\{"type":"text","text":")(?:[Nn]o[ ,.!]\|[Nn]ope\b\|[Dd]on.?t\b\|[Ii]nstead\b\|[Ww]rong\b\|[Ww]hy did you\|[Ii] said\b\|[Uu]ndo\b\|[Ss]top\b\|[Nn]ever\b)` |

(In the table, `\|` means a plain `|` in the pattern.)

For details worth naming in a fix, run these with `output_mode: "content"`, `-o: true` and `head_limit: 200`, and collect the distinct names from the session files you kept:
- Missing tools: `[A-Za-z0-9_.-]+: command not found|The term '[^']+' is not recognized|No module named '[^']+'|[A-Za-z0-9_.-]+ is not installed`
- Blocked sites: `user agent: \['[^']+'\]`
- Your corrections: the correction pattern above with `-o: false`, `output_mode: "content"`, `head_limit: 6`. Quote at most the first 60 characters of each.

The first two searches can also match text that only quotes an error. Leave out anything that isn't a real tool, package or site name, and name no more tools than the count above supports.

## 3. Write the retro

Keep it short:
- One line: how many sessions you looked at, how many tool errors, interrupts and corrections.
- A table of the problems that happened, most frequent first: times, sessions, and named details (which tools, which sites).
- One line saying these are counts of known patterns, not a full analysis, and that the full version (scores, cost in tokens, trends, an HTML report) is the `agent-retro` plugin by the same author.

## 4. Offer fixes

For each problem that happened at least twice, take its rule from this table, filling in the named details:

| Problem | Rule |
|---|---|
| Shell quoting broke | Write multi-line scripts to a file and run the file; don't squeeze them into a one-line shell command. |
| Missing tool or package | These aren't installed here: {names}. Don't call them; use an alternative or ask before installing. |
| Edit didn't match the file | Re-read a file right before editing it if a script or formatter may have changed it, and copy the exact text. |
| Python script crashed | Run Python from a .py file rather than inline, and check inputs such as JSON and text encodings before parsing them. |
| Website blocked | Don't search or fetch {names}; it's blocked for the agent. |
| File or folder not found | List a folder before using a path inside it, and use one path style consistently. |
| You interrupted | Before a multi-step task, give a two or three line plan first. |
| You corrected the agent | Draft one short rule (at most 25 words, plain text) for the most common theme in the quoted corrections. |

Read the project's `CLAUDE.md` (in the current folder) and `~/.claude/CLAUDE.md` if they exist, and drop any rule already in either.

Ask with one AskUserQuestion call holding two questions:
- "Which rules should be added?": `multiSelect: true`, up to four options. Label: 2–5 words naming the habit. Description: the exact line, then " — " and the problem it fixes.
- "Where should they go?": first option "This project (Recommended)" with that project file's path as its description; second option "Just me, every project" with `~/.claude/CLAUDE.md`.

If nothing is ticked, say nothing changed and stop. Otherwise add only the ticked lines to the chosen file with the Edit tool (or Write if the file doesn't exist yet), under a heading `## From retro-lite (YYYY-MM-DD)` with today's date, one `- ` bullet per line, leaving everything else in the file as it was. Then show what was added.

If you can't ask questions (a non-interactive run), print the proposed lines and change nothing.
