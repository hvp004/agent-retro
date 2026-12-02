"""agent-retro HTML report: one self-contained page built from retro.py's report dict.

Stdlib only. Charts are inline SVG drawn here; nothing is loaded from the network (no CDN, fonts or scripts from
elsewhere), so the page works offline and leaks nothing. The page contains session titles and short prompt
snippets, so it is written to the user's own machine only.

Colours are GitHub Primer (dark default, light via the toggle); the choice is remembered in localStorage.
"""
from collections import Counter
from html import escape

CSS = """
:root{color-scheme:dark;--bg:#0d1117;--panel:#161b22;--border:#30363d;--grid:#21262d;--fg:#e6edf3;--muted:#8b949e;
--accent:#4493f8;--good:#3fb950;--bad:#f85149;--warn:#d29922;--severe:#db6d28;--neutral:#6e7681;--chip:#1f2a37}
:root[data-theme="light"]{color-scheme:light;--bg:#ffffff;--panel:#f6f8fa;--border:#d0d7de;--grid:#eaeef2;--fg:#1f2328;
--muted:#59636e;--accent:#0969da;--good:#1a7f37;--bad:#cf222e;--warn:#9a6700;--severe:#bc4c00;--neutral:#818b98;--chip:#ddf4ff}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--fg);font:15px/1.55 -apple-system,BlinkMacSystemFont,"Segoe UI","Noto Sans",Helvetica,Arial,sans-serif}
.wrap{max-width:1040px;margin:0 auto;padding:28px 16px 64px}
header{display:flex;justify-content:space-between;align-items:flex-start;gap:16px;flex-wrap:wrap}
h1{font-size:26px;margin:0}
h2{font-size:18px;margin:36px 0 10px}
.sub{color:var(--muted);margin:4px 0 0}
#theme{background:var(--panel);color:var(--fg);border:1px solid var(--border);border-radius:6px;padding:6px 12px;cursor:pointer;font:inherit}
.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:12px;margin-top:22px}
.tile{background:var(--panel);border:1px solid var(--border);border-radius:10px;padding:12px 14px}
.tile .k{color:var(--muted);font-size:12px}
.tile .v{font-size:26px;font-weight:650;font-variant-numeric:tabular-nums}
.tile .n{color:var(--muted);font-size:12px}
.up{color:var(--good)} .down{color:var(--bad)}
.card{background:var(--panel);border:1px solid var(--border);border-radius:10px;padding:14px 16px}
.tablewrap{overflow-x:auto;border:1px solid var(--border);border-radius:10px}
table{border-collapse:collapse;width:100%;font-size:14px}
th,td{padding:9px 12px;border-bottom:1px solid var(--grid);text-align:left;vertical-align:top}
th{color:var(--muted);font-size:12px;font-weight:600;background:var(--panel)}
tr:last-child td{border-bottom:0}
td.num,th.num{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
.score{font-weight:650}
.chip{display:inline-block;background:var(--chip);border-radius:999px;padding:1px 9px;margin:2px 4px 2px 0;font-size:12.5px;white-space:nowrap}
.part{color:var(--muted);font-size:12px;margin-left:6px}
.finding{background:var(--panel);border:1px solid var(--border);border-radius:10px;padding:12px 14px;margin:10px 0}
.finding .issue{font-weight:600}
.finding .ex{color:var(--muted);font-size:13px;margin-top:4px}
.fixrow{display:flex;gap:10px;align-items:flex-start;margin-top:8px}
.fix{flex:1;background:var(--bg);border:1px solid var(--border);border-radius:6px;padding:8px 10px;font-size:14px}
.copy{background:var(--panel);color:var(--fg);border:1px solid var(--border);border-radius:6px;padding:6px 10px;cursor:pointer;font:inherit;font-size:13px}
.empty{color:var(--muted)}
.tests{display:flex;gap:24px;flex-wrap:wrap}
.cost .v{font-size:36px;font-weight:700}
.cost .v small{font-size:17px;font-weight:600;color:var(--muted)}
.cost .k{color:var(--fg);font-weight:600;font-size:14px}
.v.accent{color:var(--accent)} .v.severe{color:var(--severe)}
.bars{margin-top:12px}
.brow{display:grid;grid-template-columns:200px 1fr 64px;align-items:center;gap:10px;margin:5px 0;font-size:13.5px}
.brow .l{text-align:right}
.brow .b{height:14px;border-radius:4px;background:var(--accent)}
.brow .b.top{background:var(--severe)}
.brow .n{text-align:right;font-variant-numeric:tabular-nums}
svg text{font-family:inherit}
footer{color:var(--muted);font-size:12.5px;margin-top:48px;border-top:1px solid var(--border);padding-top:14px}
"""

JS = """
(function(){
  var root=document.documentElement, btn=document.getElementById('theme');
  try{var t=localStorage.getItem('agent-retro-theme'); if(t) root.setAttribute('data-theme',t);}catch(e){}
  function label(){btn.textContent = root.getAttribute('data-theme')==='light' ? 'Dark' : 'Light';}
  label();
  btn.onclick=function(){
    var t = root.getAttribute('data-theme')==='light' ? 'dark' : 'light';
    root.setAttribute('data-theme',t); label();
    try{localStorage.setItem('agent-retro-theme',t);}catch(e){}
  };
  document.querySelectorAll('.copy').forEach(function(b){
    b.onclick=function(){
      var text=b.parentNode.querySelector('.fix').textContent;
      function done(){b.textContent='Copied'; setTimeout(function(){b.textContent='Copy';},1500);}
      if(navigator.clipboard){navigator.clipboard.writeText(text).then(done,function(){});}
      else{var r=document.createRange(); r.selectNodeContents(b.parentNode.querySelector('.fix'));
           var s=getSelection(); s.removeAllRanges(); s.addRange(r); document.execCommand('copy'); done();}
    };
  });
})();
"""


def _e(x):
    return escape(str(x), quote=True)


def trend_svg(weekly):
    """Line chart of weekly average score (0-100). Needs 2+ weeks."""
    if len(weekly) < 2:
        return '<p class="empty">The trend appears once history covers two or more weeks.</p>'
    w, h, l, r, t, b = 960, 240, 44, 20, 16, 34
    n = len(weekly)
    x = lambda i: l + 28 + (w - l - r - 56) * i / (n - 1)   # keep points (and their labels) off the axis
    y = lambda v: t + (h - t - b) * (100 - v) / 100
    out = [f'<svg viewBox="0 0 {w} {h}" width="100%" role="img" aria-label="Weekly average score: '
           + _e(", ".join(f"week of {p['week']} {p['avg_score']}" for p in weekly)) + '">']
    for v in (0, 25, 50, 75, 100):
        out.append(f'<line x1="{l}" x2="{w - r}" y1="{y(v):.1f}" y2="{y(v):.1f}" stroke="var(--grid)"/>'
                   f'<text x="{l - 8}" y="{y(v) + 4:.1f}" fill="var(--muted)" font-size="12" text-anchor="end">{v}</text>')
    pts = " ".join(f"{x(i):.1f},{y(p['avg_score']):.1f}" for i, p in enumerate(weekly))
    out.append(f'<polyline points="{pts}" fill="none" stroke="var(--accent)" stroke-width="2.5" stroke-linejoin="round"/>')
    for i, p in enumerate(weekly):
        out.append(f'<circle cx="{x(i):.1f}" cy="{y(p["avg_score"]):.1f}" r="5" fill="var(--accent)" stroke="var(--panel)" stroke-width="2">'
                   f'<title>Week of {_e(p["week"])}: {p["avg_score"]} across {p["sessions"]} sessions</title></circle>'
                   f'<text x="{x(i):.1f}" y="{y(p["avg_score"]) - 12:.1f}" fill="var(--fg)" font-size="12.5" text-anchor="middle">{p["avg_score"]}</text>'
                   f'<text x="{x(i):.1f}" y="{h - 10}" fill="var(--muted)" font-size="12" text-anchor="middle">{_e(p["week"][5:])}</text>')
    out.append("</svg>")
    return "".join(out)


def kinds_svg(kinds, labels):
    """Horizontal bars: tool errors by kind."""
    rows = [(labels.get(k, k), n) for k, n in kinds.most_common() if n]
    if not rows:
        return '<p class="empty">No tool errors in this period.</p>'
    bar_h, gap, l, w = 20, 12, 230, 960
    h = len(rows) * (bar_h + gap) + 8
    top = max(n for _, n in rows)
    out = [f'<svg viewBox="0 0 {w} {h}" width="100%" role="img" aria-label="Tool errors by kind: '
           + _e(", ".join(f"{lab} {n}" for lab, n in rows)) + '">']
    for i, (lab, n) in enumerate(rows):
        yy = 4 + i * (bar_h + gap)
        bw = (w - l - 70) * n / top
        fill = "var(--neutral)" if lab == labels.get("other", "Other errors") else "var(--accent)"
        out.append(f'<text x="{l - 12}" y="{yy + 15}" fill="var(--fg)" font-size="13.5" text-anchor="end">{_e(lab)}</text>'
                   f'<rect x="{l}" y="{yy}" width="{bw:.1f}" height="{bar_h}" rx="4" fill="{fill}"/>'
                   f'<text x="{l + bw + 8:.1f}" y="{yy + 15}" fill="var(--fg)" font-size="13.5" font-weight="600">{n}</text>')
    out.append("</svg>")
    return "".join(out)


EXTRA_LABELS = {"corrections": "Your corrections (upper bound)", "interrupts": "Interrupts"}


def cost_card(w, labels, sessions=0):
    """The headline of what friction cost: four tiles and the output tokens wasted per problem."""
    by = (w or {}).get("by_kind") or {}
    tot = (w or {}).get("total") or {}
    sh = (w or {}).get("share_pct") or {}
    lab = lambda k: EXTRA_LABELS.get(k) or labels.get(k, k)
    errs = sum(v["events"] for k, v in by.items() if k not in EXTRA_LABELS)
    named = errs - (by.get("other") or {}).get("events", 0)
    classified = f"{round(100 * named / errs)}% sorted into a kind with a specific fix" if errs else "no tool errors"
    per = {k: v["output_tokens"] / v["events"] for k, v in by.items() if v.get("events")}
    worst = max(per, key=per.get) if per else None
    worst_v = f'{per[worst] / 1000:.1f}<small>k</small>' if worst and per[worst] >= 1000 else (f"{per[worst]:.0f}" if worst else "—")
    tiles = [
        ("", f'{tot.get("events", 0)}', "recurring problems", classified),
        ("accent", f'{sh.get("requests", 0)}<small>%</small>', "of all requests",
         f'spent recovering ({tot.get("extra_requests", 0)} extra)'),
        ("accent", f'{sh.get("output_tokens", 0)}<small>%</small>', "of output tokens",
         f'wasted: {tot.get("output_tokens", 0) / 1000:.0f}k · ≈ ${tot.get("usd", 0):.2f} API-equiv.'),
        ("severe", worst_v, "tokens per incident", f"{_e(lab(worst)).lower()}, the costliest" if worst else ""),
    ]
    tiles_html = "".join(f'<div class="tile"><div class="v {c}">{v}</div><div class="k">{k}</div><div class="n">{n}</div></div>'
                         for c, v, k, n in tiles)
    ranked = sorted(by.items(), key=lambda kv: -kv[1]["output_tokens"])
    top, rest = ranked[:5], ranked[5:]
    rows = [(lab(k), v["output_tokens"]) for k, v in top]
    if rest:
        rows.append(("Everything else", sum(v["output_tokens"] for _, v in rest)))
    big = max((n for _, n in rows), default=0) or 1
    bars = "".join(
        f'<div class="brow"><div class="l">{_e(l)}</div><div><div class="b{" top" if i == 0 else ""}" '
        f'style="width:{100 * n / big:.1f}%"></div></div><div class="n">{n / 1000:.1f}k</div></div>'
        for i, (l, n) in enumerate(rows))
    alll = (w or {}).get("all") or {}
    return (f'<div class="tiles cost">{tiles_html}</div>'
            f'<div class="card bars" role="img" aria-label="Output tokens wasted by problem: '
            + _e(", ".join(f"{l} {n}" for l, n in rows)) + '">'
            f'<div style="font-weight:600;margin-bottom:6px">Output tokens wasted, by problem</div>{bars}</div>'
            f'<p class="sub">{sessions} sessions · {alll.get("requests", 0):,} requests to Claude</p>')


def waste_html(w, labels, sessions=0):
    """What friction cost: a table per kind, with its share of all usage."""
    tot = (w or {}).get("total") or {}
    if not tot.get("extra_requests"):
        return ""
    lab = lambda k: EXTRA_LABELS.get(k) or labels.get(k, k)
    rows = "".join(
        f'<tr><td>{_e(lab(k))}</td><td class="num">{v["events"]}</td><td class="num">{v["extra_requests"]}</td>'
        f'<td class="num">{v["output_tokens"]:,}</td><td class="num">{v["context_tokens"]:,}</td>'
        f'<td class="num">${v["usd"]:.2f}</td></tr>' for k, v in w["by_kind"].items())
    sh = w.get("share_pct") or {}
    return (f'<h2>What friction cost</h2>{cost_card(w, labels, sessions)}<p class="sub">{tot["extra_requests"]} extra requests ({sh.get("requests")}% of '
            f'all), {tot["output_tokens"]:,} output tokens ({sh.get("output_tokens")}%), ≈ ${tot["usd"]:.2f} '
            'API-equivalent. Context is the conversation re-sent with each extra request, mostly from cache.</p>'
            '<div class="tablewrap"><table><tr><th>Problem</th><th class="num">Times</th><th class="num">Extra requests</th>'
            '<th class="num">Output tokens</th><th class="num">Context re-sent</th><th class="num">≈ $</th></tr>'
            + rows + "</table></div>")


def effect_html(effects, labels):
    """Rules added with /agent-retro:apply: how often their problem happened before vs after."""
    if not effects:
        return ""
    lab = lambda k: EXTRA_LABELS.get(k) or labels.get(k, k)
    rows = []
    for e in effects:
        b, a = e.get("before") or {}, e.get("after") or {}
        cls = {"fewer": "up", "more": "down"}.get(e["verdict"], "")
        rows.append(f'<tr><td>{_e(e["line"])}<div class="sub">{_e(lab(e["kind"]))} · added {_e(e["date"])}</div></td>'
                    f'<td class="num">{b.get("per_session", "—")}<div class="sub">{b.get("sessions", 0)} sessions</div></td>'
                    f'<td class="num">{a.get("per_session", "—")}<div class="sub">{a.get("sessions", 0)} sessions</div></td>'
                    f'<td class="{cls}">{_e(e["verdict"])}</td></tr>')
    return ('<h2>Did the rules help?</h2><p class="sub">Per session, before and after each line was added to CLAUDE.md '
            'with /agent-retro:apply. A verdict needs at least 3 sessions after.</p><div class="tablewrap"><table>'
            '<tr><th>Rule</th><th class="num">Before</th><th class="num">After</th><th>Verdict</th></tr>'
            + "".join(rows) + "</table></div>")


def render(rep, labels, max_rows=10):
    """The whole page as a string."""
    sessions = rep.get("sessions") or []
    hist = rep.get("history") or {}
    weekly = hist.get("weekly") or []
    t = rep.get("totals") or {}
    kinds = Counter()
    for s in sessions:
        kinds.update(s.get("error_kind_counts") or {})

    delta = ""
    if len(weekly) >= 2:
        d = weekly[-1]["avg_score"] - weekly[-2]["avg_score"]
        cls = "up" if d > 0 else "down" if d < 0 else ""
        delta = f'<span class="{cls}">{"+" if d > 0 else ""}{d}</span> vs the week before'
    score = rep.get("overall_score")
    tiles = [
        ("Overall score", "—" if score is None else f"{score}/100", delta or "average of the sessions below"),
        ("Sessions", rep.get("session_count", 0), _e(rep.get("scope", ""))),
        ("Your corrections", t.get("corrections", 0),
         f"{t.get('interrupts', 0)} interrupt{'' if t.get('interrupts', 0) == 1 else 's'}"),
        ("Tool errors", t.get("tool_errors", 0), f"{t.get('permission_denials', 0)} blocked by permissions"),
    ]
    tiles_html = "".join(f'<div class="tile"><div class="k">{k}</div><div class="v">{v}</div><div class="n">{n}</div></div>'
                         for k, v, n in tiles)

    worst = sorted(sessions, key=lambda s: s.get("score", 100))
    clean = sum(1 for s in worst if s.get("score") == 100)
    shown = [s for s in worst if s.get("score", 100) < 100][:max_rows]
    rows = []
    for s in shown:
        name = s.get("title") or s.get("first_prompt") or s.get("session_id", "")[:8]
        part = '<span class="part">(part)</span>' if s.get("partial") else ""
        chips = "".join(f'<span class="chip">{_e(r)}</span>' for r in s.get("score_reasons") or [])
        cost = "—" if s.get("cost_usd") is None else f"${s['cost_usd']:.2f}"
        rows.append(f'<tr><td>{_e(name)}{part}</td><td class="num score">{s.get("score")}</td><td>{chips}</td>'
                    f'<td class="num">{s.get("prompts", 0)}</td><td class="num">{cost}</td></tr>')
    table = ('<div class="tablewrap"><table><tr><th>Session</th><th class="num">Score</th><th>Why it lost points</th>'
             '<th class="num">Prompts</th><th class="num">Cost</th></tr>' + "".join(rows) + "</table></div>") if rows \
        else '<p class="empty">Every session scored 100.</p>'
    more = len([s for s in worst if s.get("score", 100) < 100]) - len(shown)
    note = []
    if more > 0:
        note.append(f"{more} more below 100 not shown")
    if clean:
        note.append(f"{clean} clean session{'s' if clean != 1 else ''} (100) left out")
    table += f'<p class="sub">{"; ".join(note)}.</p>' if note else ""

    finds = []
    for f in rep.get("findings") or []:
        ex = f.get("examples") or []
        ex_html = f'<div class="ex">e.g. {"; ".join("“" + _e(x) + "”" for x in ex)}</div>' if ex else ""
        finds.append(f'<div class="finding"><div class="issue">{_e(f.get("issue", ""))}</div>{ex_html}'
                     f'<div class="fixrow"><div class="fix">{_e(f.get("fix", ""))}</div>'
                     f'<button class="copy" type="button">Copy</button></div></div>')

    tests = ""
    if t.get("test_runs"):
        tests = ('<h2>Tests</h2><div class="tests">'
                 f'<div class="tile"><div class="k">Test runs</div><div class="v">{t["test_runs"]}</div></div>'
                 f'<div class="tile"><div class="k">Failing → passing</div><div class="v up">{t.get("red_to_green", 0)}</div>'
                 '<div class="n">suites fixed</div></div>'
                 f'<div class="tile"><div class="k">Left failing</div><div class="v{" down" if t.get("tests_left_failing") else ""}">'
                 f'{t.get("tests_left_failing", 0)}</div></div></div>')

    when = _e((rep.get("generated_at") or "")[:16].replace("T", " "))
    return f"""<!doctype html>
<html lang="en" data-theme="dark">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>agent-retro report</title>
<style>{CSS}</style>
</head>
<body>
<div class="wrap">
<header>
  <div><h1>agent-retro</h1><p class="sub">How your Claude Code sessions went · {_e(rep.get("scope", ""))} · {when} UTC</p></div>
  <button id="theme" type="button" aria-label="Switch light or dark"></button>
</header>
<div class="tiles">{tiles_html}</div>
<h2>Weekly average score</h2>
<div class="card">{trend_svg(weekly)}</div>
<h2>Lowest-scoring sessions</h2>
{table}
<h2>Findings</h2>
{"".join(finds) or '<p class="empty">No recurring friction found.</p>'}
{waste_html(rep.get("waste"), labels, rep.get("session_count", 0))}
{effect_html(rep.get("rules_effect"), labels)}
<h2>Tool errors by kind</h2>
<div class="card">{kinds_svg(kinds, labels)}</div>
{tests}
<footer>Made by agent-retro from your local Claude Code logs. This page was written to your machine only; it loads nothing from the internet.</footer>
</div>
<script>{JS}</script>
</body>
</html>
"""
