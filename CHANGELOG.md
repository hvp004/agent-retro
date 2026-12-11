# Changelog

## Unreleased

- **Retro Lite 0.2.1**: no longer pre-approves the question dialog, which the Claude directory allows only for Verified publishers. The dialog works the same.
- **Retro Lite 0.2.0**: reviews only the conversation you're in, and the rules you tick last until that session ends. It no longer reads session logs or edits CLAUDE.md, because the Claude directory's policy doesn't allow plugins to read chat history or change Claude's behavior across sessions. For patterns across sessions and CLAUDE.md rules, use the full Retro.
- **Retro Lite 0.1.1**: the Claude directory's automatic text check refused 0.1.0. Removed the install commands from its README, the web address and argument variable from its command, and every mention of CLAUDE.md that isn't needed to read or edit that file. Same problems counted, same rules offered.
- Retro Lite now picks the newest sessions. It assumed Glob lists the newest files first, but Glob can list the oldest first, so it could review the wrong ones.

## 0.2.3 — 2026-12-05

- Retro no longer crashes when it can't write its own files, for example under Claude Code's sandbox mode, which blocks writes outside the project. `/agent-retro:retro` still gives the full report and says the history wasn't saved; `/agent-retro:apply` still lists its lines and adds the ticked ones with `--text` ([#22](https://github.com/hvp004/agent-retro/pull/22)).
- An eval suite for `claude plugin eval` (`plugins/agent-retro/evals/`): `/agent-retro:retro` and `/agent-retro:apply` on three demo sessions, graded on what Claude writes from the analyzer's output. It runs on Linux and macOS, but its write-up graders can't pass yet: Claude Code's eval sandbox blocks the command's temp file ([#23](https://github.com/hvp004/agent-retro/pull/23)).

## 0.2.2 — 2026-12-02

Retro Lite ships alongside as its own plugin and version ([retro-lite-v0.1.0](https://github.com/hvp004/agent-retro/releases/tag/retro-lite-v0.1.0)).

- `/agent-retro:retro` reads a compact summary (`--format brief`) instead of the full JSON report: about 95% fewer tokens in your conversation (a 30-day, all-projects run drops from ~19,900 to ~930 tokens). The full report is still `--format json`.
- Before/after now measures rules aimed at interrupts, undone edits, retries, failing tests and permission denials from the right counts ([#18](https://github.com/hvp004/agent-retro/pull/18)).
- **Retro Lite** (`plugins/retro-lite`): an instructions-only plugin with no code. `/retro-lite:retro` counts recurring problems in recent sessions with Claude's Grep tool (patterns anchored to real tool results and typed prompts) and offers CLAUDE.md rules you pick. It's the version that can be listed in the Claude directory as a Community plugin, where scripts are accepted only from Verified organizations.
- A README in the plugin folder, as the directory's pre-submission checklist asks: what Retro does, install, both commands, and what it runs, reads, writes and sends.
- `.gitattributes` removed: the checklist stops validation on content-rewriting attributes such as `eol`. Every file is already committed with LF line endings.

## 0.2.1 — 2026-12-02

- The plugin is listed as **Retro** (`displayName`), and its author is Harsh Pandya with a link to GitHub.
- The HTML report's "What friction cost" section opens with a summary card: recurring problems, share of requests and output tokens spent recovering, the costliest problem per incident, and a bar chart of output tokens wasted by problem.
- Runs of `/agent-retro:apply` are no longer scored as work, the same as `/agent-retro:retro` runs.
- README: Retro title, results card from a real report, images that follow the GitHub theme, and reference material moved to [docs/HOW-IT-WORKS.md](docs/HOW-IT-WORKS.md).

## 0.2.0 — 2026-12-02

The first public release.

### Commands
- **`/agent-retro:retro`** scores your recent Claude Code sessions from the local logs and writes a short retrospective: overall score, weekly trend, the lowest-scoring sessions with their reasons, what friction cost, test progress, and the top fixes. It never edits anything. ([#1](https://github.com/hvp004/agent-retro/pull/1), [#2](https://github.com/hvp004/agent-retro/pull/2))
- **`/agent-retro:apply`** turns the top findings into one-line CLAUDE.md instructions. You tick the ones you want in a dialog and choose this project or every project; only those lines are added, and the diff is shown. Permission findings are listed for review, never auto-allowed. ([#9](https://github.com/hvp004/agent-retro/pull/9))

### Scoring and signals
- Scores 0–100 that weigh your friction (corrections, interrupts, rejected calls) above errors the agent recovered from, with priors so short sessions aren't punished, and the reasons behind every point lost. ([#3](https://github.com/hvp004/agent-retro/pull/3))
- Tool errors sorted into eight kinds, each with a specific fix that names the details: shell quoting, edit mismatch, missing tool or package, blocked website, path not found, Python crash, wrong arguments, blocked command. ([#4](https://github.com/hvp004/agent-retro/pull/4))
- Scores the work done in the current folder, wherever the session started. ([#5](https://github.com/hvp004/agent-retro/pull/5))
- Edits the agent later undid, and test runs: suites fixed (failing → passing) and suites left failing. ([#6](https://github.com/hvp004/agent-retro/pull/6))
- What friction cost: extra requests, tokens and API-equivalent dollars per problem. Also before/after for every rule added with `apply`. See [docs/MEASUREMENT.md](docs/MEASUREMENT.md). ([#10](https://github.com/hvp004/agent-retro/pull/10))

### Reports and history
- A local history file keeps one line per scored session (numbers only, never prompt text, titles or error messages), so scores outlive Claude Code's log cleanup and show a weekly trend. `--no-history` skips it; `--forget` deletes it. ([#7](https://github.com/hvp004/agent-retro/pull/7))
- `--html` writes a self-contained report page: charts drawn as inline SVG, nothing loaded from the internet, dark and light themes. ([#8](https://github.com/hvp004/agent-retro/pull/8))

## 0.1.0 — 2026-12-01

Initial skeleton: marketplace and plugin manifests, the first `/retro` command and analyzer. Never released.
