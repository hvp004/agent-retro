---
description: Score recent Claude Code sessions for this project — friction, churn, tool errors, cost — and suggest fixes
argument-hint: "[--days N] [--all-projects] [--session ID]"
allowed-tools: Bash(python3:*), Bash(python:*)
---

## Analyzer output

!`python3 "${CLAUDE_PLUGIN_ROOT}/scripts/retro.py" --format json $ARGUMENTS || python "${CLAUDE_PLUGIN_ROOT}/scripts/retro.py" --format json $ARGUMENTS`

## Your task

The JSON above is agent-retro's analysis of the user's local Claude Code session logs. Do not run it again. Turn it into a short retrospective:

- One line with `overall_score` (0–100), `session_count` and `scope` (the folder whose work was scored, or "all projects").
- Sessions with `partial: true` only partly happened in this folder; only that part was scored. Mark them "(part)". Their cost is blank because Claude Code records cost for whole sessions only.
- A small table of the sessions, lowest score first: title (or first_prompt), score, the session's `score_reasons` joined with "; ", prompts, cost_usd. Show at most 10 rows; mention how many clean (100) sessions were left out.
- If `waste.total.extra_requests` > 0, one line on what friction cost: extra requests and their share of all requests, output tokens, and the API-equivalent dollars (say "API-equivalent": on a subscription plan nothing extra is billed).
- If `rules_effect` is not empty, a short list: each rule added with /agent-retro:apply, its problem per session before → after, and the verdict ("too early" until 3 sessions have passed).
- If `history.weekly` has two or more weeks, one line on the trend: the weekly average scores, oldest first, and whether things are getting better or worse.
- If `totals.test_runs` > 0, one line on test progress: how many runs, how many failing suites were fixed (`red_to_green` — say this as a good sign), and how many were left failing (`tests_left_failing`).
- The top 3 `findings` in the order given, each as its `issue` followed by its `fix`. Keep the named details (which tool is missing, which site is blocked, which Python error) — they make the fix specific. Do not guess causes the analyzer didn't report. Where it helps, phrase the fix as a ready-to-paste CLAUDE.md line.
- If there is no JSON or `sessions` is empty, say no sessions matched for this folder and suggest `/agent-retro:retro --days 30` or `--all-projects`.

- If the JSON has `html_report`, end with one line giving that path so the user can open the page. Do not open it yourself.

Keep it brief. Do not paste the raw JSON. Do not quote the user's prompts beyond the short snippets the analyzer already provides.
