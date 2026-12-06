# Retro eval suite

Checks what Claude does with Retro's output, which unit tests can't: given the analyzer's numbers, does `/agent-retro:retro` write a useful retrospective, and does `/agent-retro:apply` propose lines without changing anything when nobody can answer its question? It runs with `claude plugin eval`.

## Cases

| Case | Runs | Checks |
|---|---|---|
| `retro-summary` | `/agent-retro:retro` on the demo logs | the score (65), the named problems (`jq`, `JSONDecodeError`/`KeyError`), "API-equivalent" cost, no raw JSON pasted, plus an LLM judge on the whole write-up |
| `apply-dry-run` | `/agent-retro:apply` with nobody to answer | the numbered lines (incl. one for `jq`), the `--write-rules` command, no `CLAUDE.md` written, plus an LLM judge |

## Demo logs

`fixtures/logs/demo-shop/` holds three made-up sessions for a "demo shop" project, with problems that recur on purpose:

- a Python script crashing twice (`JSONDecodeError`, `KeyError`)
- `jq` not installed, twice
- two corrections from the user
- one clean session

`fixtures/make_logs.py` regenerates them. Each case's `setup.sh` copies them into the eval's workspace, and the prompt points the analyzer there with `--root logs`. It also keeps history inside the workspace (`--history-file logs/history.jsonl`), so a run never touches your real `~/.claude`.

## Run it

It needs Linux or macOS: the cases let the analyzer run in a shell, and `claude plugin eval` only allows that inside its sandbox, which Windows doesn't have. On Windows, use WSL (Ubuntu) with Claude Code installed and signed in there.

From the repo root:

```
claude plugin eval ./plugins/agent-retro --scaffold --trust-plugin \
  --allow-tools "Bash(python3:*)" "Bash(python:*)"
```

- `--scaffold` runs the cases' `setup.sh` (it only copies the demo logs).
- `--allow-tools` lets the command's analyzer line run, limited to `python3`/`python`.
- Add `--runs 1 --ablation none --no-publish` for a quick, cheaper check. By default each case runs 3 times, plus a baseline without the plugin.

Results go to `evals/results/` (git-ignored).

## Status

Blocked by Claude Code 2.1.337's eval sandbox. The analyzer runs and prints the right numbers, but the shell wrapper then fails to write its own temp file:

```
/bin/bash: line 1: /tmp/claude-eval-…/tmp/claude-0/cwd-…: Read-only file system
```

Claude Code treats the command as failed, so Claude never gets a turn (0 turns), and the error becomes the reply. In the latest run:

| Grader | Result |
|---|---|
| score, `jq`, Python errors present | ✅ (they come through in the analyzer's output) |
| no `CLAUDE.md` written | ✅ |
| no raw JSON, "API-equivalent", `--write-rules` shown, LLM judges | ❌ Claude never wrote a reply |

Granting file writes to the case (`Write`) doesn't change it. The cases are ready to run as they are once plugin commands with `!` lines work under the eval sandbox.
