# What friction costs, and whether fixes help

agent-retro counts how much of a session went to recovering from problems, in requests, tokens and API-equivalent dollars. Once you add rules with `/agent-retro:apply`, it also compares how often each problem happened before and after. This page explains how both are measured and shows one real example.

## How waste is counted

Every number comes from your local Claude Code logs. Each log line records the requests Claude made, the tokens each one used, and every tool call and result.

```mermaid
sequenceDiagram
  participant C as Claude
  participant T as Tool
  C->>T: request A writes a tool call
  T-->>C: error (e.g. a Python traceback)
  Note over C: request B only exists to read the error and recover
  C->>T: request B writes a fixed call
  T-->>C: ok
```

| Problem | What counts as wasted |
|---|---|
| A failed tool call | its share of request A's **output tokens** (the call it wrote), plus request B: one **extra request**, its output tokens, and the **context** it re-sends. If several results came back together, each failure gets its share of request B. |
| A correction ("no, …", "instead …") | every request since your previous prompt: the work you pushed back on. This is an **upper bound**, because part of that work may have been kept. |
| Permission denials, calls you rejected, failing test runs | not counted as waste. Denials and rejections are safety working as intended, and a failing test run is a result, not a mistake. |

**Context re-sent** is the conversation sent again with each extra request. It looks huge, but most of it is served from the prompt cache, which is billed at about a tenth of normal input. That's why millions of context tokens add up to dollars, not hundreds of dollars.

**Dollars** are API-equivalent: each session's own cost per request, from Claude Code's cost record, times its extra requests. Sessions without a cost record use the median rate. On a subscription plan nothing extra is billed; the dollars show what the waste would cost on the API.

## A real example

The author's own 22 sessions over two weeks: 2,733 requests, 3.0M output tokens, 693M context tokens. The median cost was $0.06 per request.

| Problem | Times | Extra requests | Output tokens | Context re-sent | ≈ $ |
|---|---:|---:|---:|---:|---:|
| Python script crashed | 25 | 25 | 42,982 | 8,187,079 | $1.56 |
| Your corrections (upper bound) | 7 | 24 | 24,131 | 2,500,048 | $1.77 |
| Missing tool or package | 19 | 19 | 19,596 | 2,509,959 | $1.19 |
| Shell quoting or syntax broke | 13 | 13 | 85,712 | 3,466,483 | $0.81 |
| Edit didn't match the file | 12 | 12 | 38,690 | 4,123,329 | $0.76 |
| File or folder not found | 7 | 7 | 7,057 | 649,395 | $0.42 |
| Website blocked | 5 | 5 | 4,910 | 389,117 | $0.31 |
| Other errors | 4 | 4 | 10,172 | 530,384 | $0.27 |
| Command blocked before it ran | 2 | 2 | 771 | 237,847 | $0.11 |
| Wrong command arguments | 2 | 2 | 1,077 | 397,690 | $0.12 |
| **All** | **96** | **113** | **235,097** | **22,991,331** | **$7.33** |

**That's 4.1% of requests, 7.7% of output tokens and 3.3% of context.**

```mermaid
xychart-beta horizontal
  title "Output tokens wasted, by problem"
  x-axis ["Shell quoting", "Python crashed", "Edit didn't match", "Your corrections", "Missing tool", "Other", "Path not found", "Website blocked", "Wrong arguments", "Command blocked"]
  y-axis "Output tokens" 0 --> 90000
  bar [85712, 42982, 38690, 24131, 19596, 10172, 7057, 4910, 1077, 771]
```

What the example shows:
- **Friction costs a few percent, not half.** Fixing every problem above would save about one request in 25.
- **Shell quoting is the most expensive per incident,** about 6,600 output tokens each. When a long inline script fails to parse, all of it is thrown away and written again.
- **Corrections cost the most requests per event,** about 3.4 each. They also cost the person's time, which tokens don't show.
- **Missing tools are the cheapest to fix.** One CLAUDE.md line, "these aren't installed here: …", addresses 19 wasted requests.

## Did a fix help?

`/agent-retro:apply` writes rules under a dated heading, for example `## From agent-retro (2026-12-01)`. Every report then reads both CLAUDE.md files (the project's and `~/.claude/CLAUDE.md`), finds those rules, and maps each one back to the problem it addresses. A rule drafted from your corrections maps to corrections. It then compares sessions from the [history file](../README.md#history) before and after that date:

| | Before | After | Verdict |
|---|---|---|---|
| per session | how often the problem happened | the same, since the rule was added | **fewer** (at least 20% down), **more** (at least 20% up), **about the same**, or **too early** (fewer than 3 sessions after) |

This needs no extra setup, because history already keeps error-kind counts and the waste per kind for every scored session. The comparison is correlation, not proof: what you worked on also changes from week to week. A rule whose problem doesn't go down after a few weeks is a candidate for removal, since every CLAUDE.md line costs a few tokens in every session.
