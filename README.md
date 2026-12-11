<div align="center">

<img src="plugins/agent-retro/.claude-plugin/icon.png" alt="" width="96">

# Retro

**A Claude Code plugin that finds the mistakes your coding agent keeps repeating — and stops you paying for them**<br>
session scores · error kinds · token-waste measurement · CLAUDE.md fixes · before/after tracking

[![License: MIT](https://img.shields.io/badge/license-MIT-blue)](LICENSE)
[![Release v0.2.3](https://img.shields.io/badge/release-v0.2.3-3fb950?logo=github&logoColor=white)](https://github.com/hvp004/agent-retro/releases/tag/v0.2.3)
![Python standard library only](https://img.shields.io/badge/python-stdlib%20only-3776AB?logo=python&logoColor=white)
[![Tests](https://github.com/hvp004/agent-retro/actions/workflows/tests.yml/badge.svg)](https://github.com/hvp004/agent-retro/actions/workflows/tests.yml)
![No network](https://img.shields.io/badge/network-none-success)
![Claude Code plugin](https://img.shields.io/badge/Claude%20Code-plugin-D97757)

</div>

Retro (`agent-retro`) scores your agent's sessions from local logs, shows what its repeated mistakes cost in requests and tokens, and turns them into CLAUDE.md rules you pick.

![agent-retro HTML report (demo data): tiles for overall score 82/100 up 3 on the week before, 12 sessions, 4 corrections and 32 tool errors; a line chart of the weekly average score rising from 71 to 82 over seven weeks; a table of the lowest-scoring sessions with reason chips such as -18: 14 tool errors; and findings, each with a Copy button for its fix.](docs/images/html-report-light.png#gh-light-mode-only)
![agent-retro HTML report (demo data): tiles for overall score 82/100 up 3 on the week before, 12 sessions, 4 corrections and 32 tool errors; a line chart of the weekly average score rising from 71 to 82 over seven weeks; a table of the lowest-scoring sessions with reason chips such as -18: 14 tool errors; and findings, each with a Copy button for its fix.](docs/images/html-report-dark.png#gh-dark-mode-only)

<sub>The HTML report, shown with demo data.</sub>

## Index
1. [Why](#why)
2. [What you get](#what-you-get)
3. [Results](#results)
4. [Quickstart](#quickstart)
   - [Retro Lite](#retro-lite)
5. [How it works](#how-it-works)
6. [Apply fixes](#apply-fixes)
7. [Privacy](#privacy)
8. [Engineering highlights](#engineering-highlights)
9. [Commands](#commands)
10. [Docs](#docs)
11. [Develop](#develop)
12. [Roadmap](#roadmap)
13. [Author](#author)
14. [License](#license)

## Why

Coding agents repeat the same mistakes: a script that won't parse, a tool that isn't installed, an edit to a file that changed underneath them. Each one costs a retry, some tokens, and sometimes your time to correct it. Nothing tells you which mistakes keep happening, what they cost, or whether a fix helped.

## What you get

- **A score for every session, with reasons.** `/agent-retro:retro` reads your local Claude Code logs and scores each session 0–100, with the reasons behind every point lost, e.g. `-19: 18 tool errors; -13: 2 corrections`.
- **What the friction cost.** Extra requests, tokens and API-equivalent dollars, per problem.
- **Fixes you choose.** `/agent-retro:apply` turns recurring problems into one-line CLAUDE.md instructions. You tick the ones you want in a dialog.
- **Proof that a fix helped.** Later reports compare each problem before and after its rule was added.

## Results

![What friction cost, from a real HTML report: the author's own 22 sessions over two weeks (2,733 requests to Claude): 96 recurring problems, 96% sorted into a kind with a specific fix; 4.1% of all requests spent recovering (113 extra); 7.7% of output tokens wasted (235k, about $7.33 API-equivalent); 6.6k tokens per incident for shell quoting or syntax breaks, the costliest. Bar chart of output tokens wasted by problem: shell quoting or syntax broke 85.7k, Python script crashed 43.0k, edit didn't match the file 38.7k, your corrections (upper bound) 24.1k, missing tool or package 19.6k, everything else 24.0k.](docs/images/results-light.png#gh-light-mode-only)
![What friction cost, from a real HTML report: the author's own 22 sessions over two weeks (2,733 requests to Claude): 96 recurring problems, 96% sorted into a kind with a specific fix; 4.1% of all requests spent recovering (113 extra); 7.7% of output tokens wasted (235k, about $7.33 API-equivalent); 6.6k tokens per incident for shell quoting or syntax breaks, the costliest. Bar chart of output tokens wasted by problem: shell quoting or syntax broke 85.7k, Python script crashed 43.0k, edit didn't match the file 38.7k, your corrections (upper bound) 24.1k, missing tool or package 19.6k, everything else 24.0k.](docs/images/results-dark.png#gh-dark-mode-only)

<sub>The "What friction cost" section of a real HTML report: the author's own 22 sessions over two weeks.</sub>

**96** recurring problems, **4.1%** of requests and **7.7%** of output tokens spent recovering from them (≈ $7.33 API-equivalent). Shell-quoting breaks were the costliest, at about 6,600 output tokens each. [docs/MEASUREMENT.md](docs/MEASUREMENT.md) shows the full breakdown and exactly how it's counted.

## Quickstart

Requires [Claude Code](https://code.claude.com) and Python 3.8 or newer. No other dependencies.

```
/plugin marketplace add hvp004/agent-retro
/plugin install agent-retro@agent-retro
```

Then, in any project:

```
/agent-retro:retro        # score the work done in this folder over the last 7 days
/agent-retro:apply        # pick fixes to add to CLAUDE.md
```

### Retro Lite

This repo also has **Retro Lite** (`plugins/retro-lite`), an instructions-only version with no code. Claude reviews only the conversation you're in, lists what went wrong, and follows the rules you tick until the session ends. It opens no files and saves nothing, so it can't see what repeats across sessions.

```
/plugin install retro-lite@agent-retro
/retro-lite:retro
```

| | Retro | Retro Lite |
|---|---|---|
| What it reviews | your recent sessions, from their logs | the conversation you're in |
| Rules you pick | added to CLAUDE.md | followed until the session ends |
| Scores with reasons, cost in requests and tokens, trends, before/after, HTML report | ✅ | — |
| Code it ships | a standard-library Python analyzer | none: Markdown instructions only |

## How it works

```mermaid
flowchart LR
  logs["Session logs"] --> retro(["/agent-retro:retro"]) --> report["Score, cost<br/>and findings"]
  report --> apply(["/agent-retro:apply"]) --> claudemd["CLAUDE.md rules"]
  claudemd -.->|before / after| report
```

1. **Read** Claude Code's session logs for this folder, read-only.
2. **Count** the friction: your corrections and interrupts, failed tool calls, undone edits, and tests fixed or left failing.
3. **Score** each session 0–100 and give the reasons.
4. **Find** recurring problems, sort them into kinds, and attach a specific fix to each.
5. **Report**, in the chat or as an HTML page, with a weekly trend from a local history file.

Details on the signals, error kinds, scoring and history: [docs/HOW-IT-WORKS.md](docs/HOW-IT-WORKS.md).

## Apply fixes

`/agent-retro:apply` proposes up to four CLAUDE.md lines and asks which to keep. This is the real dialog in VS Code:

<img alt="Screenshot of the real Claude Code question dialog in VS Code: tabs Lines and Target; the question Which lines should be added to CLAUDE.md? with four checkbox options, each showing its line and the finding it fixes, and a Submit answers button." src="docs/images/apply-dialog.png" width="640">

1. **Claude asks.** Each option shows the exact line and the finding it fixes. Lines already in the file aren't offered. For your corrections, Claude drafts the line from your own examples.
2. **You pick** the lines, and where they go: this project's `CLAUDE.md`, or `~/.claude/CLAUDE.md` for every project.
3. **Only the ticked lines are added,** under a dated `## From agent-retro` heading, and Claude shows the diff. Nothing else in the file changes.

<details>
<summary>The whole flow, step by step (illustration)</summary>

![Illustration of /agent-retro:apply with demo data, in three panels: Claude asks which lines to add, with three of four ticked; Claude asks where they should go, with This project selected; and the resulting diff adding the three lines under a From agent-retro heading.](docs/images/apply-flow-light.png#gh-light-mode-only)
![Illustration of /agent-retro:apply with demo data, in three panels: Claude asks which lines to add, with three of four ticked; Claude asks where they should go, with This project selected; and the resulting diff adding the three lines under a From agent-retro heading.](docs/images/apply-flow-dark.png#gh-dark-mode-only)
</details>

Permission findings are never turned into allow rules. Blocked calls usually come from safety checks, so they're listed for you to review instead.

## Privacy

| | |
|---|---|
| **Reads** | Claude Code's own session logs in `~/.claude/projects/`, read-only, and the `CLAUDE.md` files it may add rules to. |
| **Writes** | `~/.claude/agent-retro/history.jsonl` (numbers only, never prompt text, titles, error messages or paths), `proposals.json` next to it, `report.html` with `--html`, and CLAUDE.md lines only when you tick them. |
| **Sends** | Nothing: no network calls, no telemetry, no CDN. The HTML report loads nothing from the internet. |
| **Your control** | `--no-history` skips the history file; `--forget` deletes it; delete `~/.claude/agent-retro/` to remove everything. |

The commands run inside your Claude Code session, so their output is part of that conversation, like anything else you ask Claude.

## Engineering highlights

- **No dependencies.** One Python standard-library analyzer (`retro.py`) plus a page builder (`report_html.py`). The charts are inline SVG drawn by the script.
- **Privacy by design.** No network access. History stores numbers only, and tests check that a session's title, prompts and error text never reach it.
- **Tested on real logs.** 98 unit tests on synthetic sessions, run by CI on Linux, Windows and macOS (Python 3.8–3.13), plus checks against real Claude Code logs, which caught false matches such as code that merely mentions `unittest` being counted as a test run.
- **Safe by default.** `/retro` never edits anything. `/apply` writes only the lines you tick, from a saved, numbered list, so nothing can change between your choice and the write. It never auto-allows permissions.
- **Built in reviewable steps.** [20+ pull requests](https://github.com/hvp004/agent-retro/pulls?q=is%3Apr+is%3Amerged), each with a description and a diagram of what changed. See the [changelog](CHANGELOG.md).

## Commands

| Command | What it does |
|---|---|
| `/agent-retro:retro` | Score the work done in this folder over the last 7 days |
| `/agent-retro:retro --days 30` | …over the last 30 days |
| `/agent-retro:retro --all-projects` | Every session, from any folder |
| `/agent-retro:retro --html [--open]` | Also write the HTML report (and open it) |
| `/agent-retro:retro --session <id>` | One session |
| `/agent-retro:retro --no-history` | Don't read or update the history file |
| `/agent-retro:retro --forget` | Delete the history file |
| `/agent-retro:apply` | Pick findings to add to CLAUDE.md |

The analyzer also runs on its own: `python3 plugins/agent-retro/scripts/retro.py --all-projects --days 14`.

## Docs

- [How it works](docs/HOW-IT-WORKS.md): the pipeline, signals, error kinds, scoring and history
- [What friction costs](docs/MEASUREMENT.md): how waste and before/after are measured, with a real example
- [Changelog](CHANGELOG.md)

## Develop

```
python3 -m unittest discover -s tests
claude plugin validate . --strict
claude plugin validate ./plugins/agent-retro --strict
```

There's also a `claude plugin eval` suite that checks what Claude writes from the analyzer's output. It needs Linux or macOS, and it can't pass yet because of a Claude Code sandbox issue: see [plugins/agent-retro/evals/README.md](plugins/agent-retro/evals/README.md).

## Roadmap

- Golden-task regression evals: replay fixed tasks after changing CLAUDE.md, skills or models, and compare. The first `claude plugin eval` cases are in; they're waiting on a Claude Code sandbox fix.
- Which skills and MCP tools actually get used, and what their descriptions cost in context

## Author

Built by **Harsh Pandya**: [GitHub @hvp004](https://github.com/hvp004).

## License

[MIT](LICENSE)
