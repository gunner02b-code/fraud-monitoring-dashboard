"""
Build the fraud monitoring dashboard: one HTML file you can open in any
browser, on a computer or a phone. No internet connection or installs needed.

It reads:
  - the transaction data in this folder (built by load_data.py from ./sql)
  - the application data from project 1 (built automatically if missing)

Run:  python3 build_dashboard.py      then open dashboard.html
"""
import html
import os
import sqlite3
import subprocess
import sys

import load_data

HERE = os.path.dirname(os.path.abspath(__file__))


def _find_project_1():
    """Project 1 lives in a sibling folder. Set FRAUD_P1_DIR to point elsewhere."""
    candidates = [os.environ.get("FRAUD_P1_DIR", ""),
                  os.path.join(HERE, "..", "synthetic-identity-fraud-detection"),
                  os.path.join(HERE, "..", "project-1-synthetic-identity")]
    for c in candidates:
        if c and os.path.exists(os.path.join(c, "generate_data.py")):
            return c
    sys.exit("Can't find project 1. Clone synthetic-identity-fraud-detection next to this "
             "folder, or set FRAUD_P1_DIR to its path.")


P1 = _find_project_1()
P1_DB = os.path.join(P1, "fraud.db")
OUT = os.path.join(HERE, "dashboard.html")
AS_OF = "December 1, 2026"


# ------------------------------------------------------------------ data
def onboarding_data():
    if not os.path.exists(P1_DB):
        print("Project 1 database not found, building it first...")
        if not os.path.exists(os.path.join(P1, "data", "applications.csv")):
            subprocess.run([sys.executable, "generate_data.py"], cwd=P1, check=True)
        subprocess.run([sys.executable, "run_analysis.py"], cwd=P1, check=True, stdout=subprocess.DEVNULL)
    c = sqlite3.connect(P1_DB)
    monthly = c.execute("""
        SELECT substr(a.app_date, 1, 7) AS month, COUNT(*) AS apps,
               SUM((f.risk_score >= 50) * l.is_fraud)       AS confirmed,
               SUM((f.risk_score >= 50) * (1 - l.is_fraud)) AS not_confirmed
        FROM applications a JOIN app_flags f USING (app_id) JOIN fraud_labels l USING (app_id)
        GROUP BY month ORDER BY month""").fetchall()
    rules = load_data.run_sql_file(c, os.path.join(P1, "sql", "03_rule_performance.sql"))
    cutoffs = load_data.run_sql_file(c, os.path.join(P1, "sql", "04_score_thresholds.sql"))
    return monthly, rules, cutoffs


# ------------------------------------------------------------------ charts
W, H = 640, 260
PAD_L, PAD_R, PAD_T, PAD_B = 48, 120, 16, 36


def nice_max(v):
    """Round the top of the axis up to a tidy number."""
    for step in (1, 2, 2.5, 5, 10, 20, 25, 50, 100, 200, 250, 500, 1000):
        if v <= step * 4:
            return step * 4, step
    return v, v / 4


def month_label(m):
    return ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"][int(m[5:7]) - 1]


def frame(top, step, n_cats, cats, unit=""):
    """Gridlines, y-axis ticks and x-axis month labels."""
    plot_w, plot_h = W - PAD_L - PAD_R, H - PAD_T - PAD_B
    parts = []
    v = 0
    while v <= top + 1e-9:
        y = PAD_T + plot_h - plot_h * v / top
        parts.append(f'<line x1="{PAD_L}" x2="{W - PAD_R}" y1="{y:.1f}" y2="{y:.1f}" class="grid"/>')
        label = f"{v:g}{unit}"
        parts.append(f'<text x="{PAD_L - 8}" y="{y + 4:.1f}" class="tick" text-anchor="end">{label}</text>')
        v += step
    band = plot_w / n_cats
    for i, c in enumerate(cats):
        parts.append(f'<text x="{PAD_L + band * (i + .5):.1f}" y="{H - 12}" class="tick" '
                     f'text-anchor="middle">{month_label(c)}</text>')
    return parts, plot_w, plot_h, band


def rounded_top_bar(x, y, w, h, cls, tip):
    r = min(4, w / 2, h)
    d = (f"M{x:.1f},{y + h:.1f} V{y + r:.1f} Q{x:.1f},{y:.1f} {x + r:.1f},{y:.1f} "
         f"H{x + w - r:.1f} Q{x + w:.1f},{y:.1f} {x + w:.1f},{y + r:.1f} V{y + h:.1f} Z")
    return f'<path d="{d}" class="{cls}" data-tip="{html.escape(tip)}"/>'


def bar_chart(cats, values, unit, title, highlight_from=None):
    top, step = nice_max(max(values))
    parts, plot_w, plot_h, band = frame(top, step, len(cats), cats, unit)
    bw = min(28, band * .5)
    for i, (c, v) in enumerate(zip(cats, values)):
        h = plot_h * v / top
        x = PAD_L + band * (i + .5) - bw / 2
        y = PAD_T + plot_h - h
        parts.append(rounded_top_bar(x, y, bw, h, "s1", f"{month_label(c)}: {v:g}{unit}"))
        if highlight_from and c >= highlight_from:
            parts.append(f'<text x="{x + bw / 2:.1f}" y="{y - 6:.1f}" class="val" text-anchor="middle">{v:g}</text>')
    return svg(parts, title)


def stacked_bar_chart(cats, series, title):
    """series: list of (name, css_class, values). 2px surface gap between segments."""
    totals = [sum(s[2][i] for s in series) for i in range(len(cats))]
    top, step = nice_max(max(totals))
    parts, plot_w, plot_h, band = frame(top, step, len(cats), cats)
    bw = min(28, band * .5)
    for i, c in enumerate(cats):
        x = PAD_L + band * (i + .5) - bw / 2
        base = PAD_T + plot_h
        for j, (name, cls, vals) in enumerate(series):
            v = vals[i]
            if v == 0:
                continue
            h = plot_h * v / top
            last = all(series[k][2][i] == 0 for k in range(j + 1, len(series)))
            gap = 2 if j > 0 else 0
            tip = f"{month_label(c)}: {v} {name.lower()}"
            if last:
                parts.append(rounded_top_bar(x, base - h, bw, h - gap, cls, tip))
            else:
                parts.append(f'<rect x="{x:.1f}" y="{base - h:.1f}" width="{bw:.1f}" height="{max(0, h - gap):.1f}" '
                             f'class="{cls}" data-tip="{html.escape(tip)}"/>')
            base -= h
    legend = "".join(f'<span class="key"><i class="sw {cls}"></i>{html.escape(name)}</span>' for name, cls, _ in series)
    return svg(parts, title), legend


def line_chart(cats, series, title):
    """series: list of (name, css_class, values). Direct labels at line ends."""
    top, step = nice_max(max(max(s[2]) for s in series))
    parts, plot_w, plot_h, band = frame(top, step, len(cats), cats)
    ends = []
    for name, cls, vals in series:
        pts = [(PAD_L + band * (i + .5), PAD_T + plot_h - plot_h * v / top) for i, v in enumerate(vals)]
        parts.append('<polyline fill="none" class="line ' + cls + '" points="' +
                     " ".join(f"{x:.1f},{y:.1f}" for x, y in pts) + '"/>')
        for (x, y), c, v in zip(pts, cats, vals):
            parts.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4" class="dot {cls}" '
                         f'data-tip="{html.escape(f"{month_label(c)}: {v} alerts, {name}")}"/>')
        ends.append([pts[-1][1], name, cls])
    ends.sort()
    for i in range(1, len(ends)):              # keep end labels from colliding
        ends[i][0] = max(ends[i][0], ends[i - 1][0] + 15)
    x_end = PAD_L + band * (len(cats) - .5) + 10
    for y, name, cls in ends:
        parts.append(f'<text x="{x_end:.1f}" y="{y + 4:.1f}" class="endlabel">{html.escape(name.split(" ", 1)[0])}</text>')
    legend = "".join(f'<span class="key"><i class="sw {cls}"></i>{html.escape(name)}</span>' for name, cls, _ in series)
    return svg(parts, title), legend


def svg(parts, title):
    return (f'<svg viewBox="0 0 {W} {H}" role="img" aria-label="{html.escape(title)}">'
            f'<title>{html.escape(title)}</title>' + "".join(parts) + "</svg>")


def table(headers, rows, caption=""):
    fmt = lambda v: "" if v is None else (f"{v:,.0f}" if isinstance(v, float) and abs(v) >= 1000
                                         else f"{v:,}" if isinstance(v, int) and abs(v) >= 10000 else str(v))
    head = "".join(f"<th>{html.escape(h.replace('_', ' '))}</th>" for h in headers)
    body = "".join("<tr>" + "".join(f"<td>{html.escape(fmt(v))}</td>" for v in r) + "</tr>" for r in rows)
    cap = f"<caption>{html.escape(caption)}</caption>" if caption else ""
    return f'<div class="tablewrap"><table>{cap}<thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>'


def card(title, subtitle, chart_svg, legend, data_table):
    return f"""
    <section class="card">
      <h3>{html.escape(title)}</h3>
      <p class="sub">{html.escape(subtitle)}</p>
      {f'<div class="legend">{legend}</div>' if legend else ''}
      <div class="chart">{chart_svg}</div>
      <details><summary>Show the numbers</summary>{data_table}</details>
    </section>"""


# ------------------------------------------------------------------ page
def build():
    print("Loading transactions and running sql/ (takes about 30 seconds)...")
    conn, res = load_data.build()
    perf_h, perf = res["t02_txn_rule_performance.sql"]
    trend_h, trend = res["t03_monthly_txn_trend.sql"]
    drift_h, drift = res["t04_rule_drift.sql"]
    ob_monthly, (ob_rules_h, ob_rules), (cut_h, cuts) = onboarding_data()

    months = [r[0] for r in trend]
    bps = [r[5] for r in trend]
    base_bps = sum(bps[:4]) / 4
    alerts = [r for r in drift if r[5].startswith("ALERT")]

    # attention list
    attention = []
    latest = months[-1]
    for m, rule, hits, usual, ratio, status in alerts:
        if m == latest:
            attention.append(("critical", "Alert", f"{rule}: {hits} hits in {month_label(m)}, "
                              f"{ratio}x the usual {usual:g}."))
    ob_last = ob_monthly[-1]
    ob_usual = sum(r[3] for r in ob_monthly[:9]) / 9
    attention.append(("serious", "Review", f"Applications: {ob_last[3]} high-score alerts in "
                      f"{month_label(ob_last[0])} with no confirmed fraud yet (usual: about {ob_usual:.0f}). "
                      "Project 1 traced these to a new ring."))
    attention.append(("warning", "Watch", f"Fraud losses were {bps[-1]:g} basis points of debit volume in "
                      f"{month_label(latest)}, against {base_bps:.0f} in June to September."))

    icons = {"critical": "&#9650;", "serious": "&#9679;", "warning": "&#9670;"}
    attention_html = "".join(
        f'<li class="st {lvl}"><span class="badge"><b aria-hidden="true">{icons[lvl]}</b> {lab}</span>'
        f'<span>{html.escape(text)}</span></li>' for lvl, lab, text in attention)

    ato = [r[6] for r in trend]
    t1 = next(r for r in perf if r[0].startswith("T1"))
    t4 = next(r for r in perf if r[0].startswith("T4"))
    tiles = [
        ("Fraud losses, " + month_label(latest), f"{bps[-1]:g} bps", f"vs {base_bps:.0f} bps Jun to Sep"),
        ("Account takeover transfers, " + month_label(latest), f"{ato[-1]}", f"vs {sum(ato[:4]) / 4:.0f} a month Jun to Sep"),
        ("Unconfirmed application alerts, " + month_label(ob_last[0]), f"{ob_last[3]}", f"vs about {ob_usual:.0f} a month before"),
        ("Best takeover rule coverage", f"{t4[5]:g}% caught", f"by T4; T1 is the most precise at {t1[4]:g}%"),
    ]
    tiles_html = "".join(f'<div class="tile"><div class="tl">{html.escape(a)}</div>'
                         f'<div class="tv">{html.escape(b)}</div><div class="ts">{html.escape(c)}</div></div>'
                         for a, b, c in tiles)

    c1 = card("Fraud losses by month", "Basis points of debit dollars (1 bp = 0.01%). Values shown for October and November.",
              bar_chart(months, bps, "", "Fraud losses in basis points by month", highlight_from="2026-10"), "",
              table(trend_h, trend))
    rules_by_month = {}
    for m, rule, hits, *_ in drift:
        rules_by_month.setdefault(rule, []).append(hits)
    line_svg, line_legend = line_chart(
        months, [(name, f"s{i + 1}", vals) for i, (name, vals) in enumerate(rules_by_month.items())],
        "Account takeover rule alerts by month")
    c2 = card("Account takeover alerts by rule", "Takeover alerts climbed in October, and all three rules ran at 2x or more in November.",
              line_svg, line_legend, table(drift_h, drift))
    ob_months = [r[0] for r in ob_monthly]
    sb_svg, sb_legend = stacked_bar_chart(
        ob_months, [("Confirmed fraud", "s1", [r[2] for r in ob_monthly]),
                    ("Not confirmed yet", "s2", [r[3] for r in ob_monthly])],
        "Application alerts at score 50 or more, by month")
    c3 = card("Application alerts (score 50+)", "October and November alerts aren't confirmed yet: a new ring.",
              sb_svg, sb_legend, table(["month", "applications", "confirmed", "not_confirmed"], ob_monthly))

    page = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Fraud monitoring dashboard</title>
<style>
.viz-root {{ color-scheme: light;
  --page:#f9f9f9; --surface-1:#ffffff; --text-primary:#191919; --text-secondary:#666666; --grid:#e6e6e6;
  --series-1:#257de0; --series-2:#f47230; --series-3:#00b894;
  --critical:#dc3c3d; --serious:#f18a59; --warning:#fbb315; }}
@media (prefers-color-scheme: dark) {{ :root:where(:not([data-theme="light"])) .viz-root {{ color-scheme: dark;
  --page:#0b0b0b; --surface-1:#191919; --text-primary:#efefef; --text-secondary:#9c9c9c; --grid:#2c2c2c;
  --series-1:#338ced; --series-2:#e76624; --series-3:#00a888; }} }}
:root[data-theme="dark"] .viz-root {{ color-scheme: dark;
  --page:#0b0b0b; --surface-1:#191919; --text-primary:#efefef; --text-secondary:#9c9c9c; --grid:#2c2c2c;
  --series-1:#338ced; --series-2:#e76624; --series-3:#00a888; }}
body {{ margin:0; }}
.viz-root {{ background:var(--page); color:var(--text-primary); min-height:100vh;
  font:15px/1.45 -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; padding:20px; box-sizing:border-box; }}
.wrap {{ max-width:1000px; margin:0 auto; }}
h1 {{ font-size:24px; margin:0 0 4px; }} h2 {{ font-size:18px; margin:28px 0 10px; }} h3 {{ font-size:16px; margin:0; }}
.sub, .note {{ color:var(--text-secondary); margin:2px 0 10px; }}
.attention {{ list-style:none; padding:0; margin:0; display:grid; gap:8px; }}
.st {{ background:var(--surface-1); border-radius:10px; padding:10px 12px; display:flex; gap:10px; align-items:flex-start; border-left:4px solid; }}
.st.critical {{ border-color:var(--critical); }} .st.serious {{ border-color:var(--serious); }} .st.warning {{ border-color:var(--warning); }}
.badge {{ font-weight:600; white-space:nowrap; min-width:72px; }}
.st.critical b {{ color:var(--critical); }} .st.serious b {{ color:var(--serious); }} .st.warning b {{ color:var(--warning); }}
.tiles {{ display:grid; grid-template-columns:repeat(auto-fit, minmax(200px, 1fr)); gap:10px; }}
.tile {{ background:var(--surface-1); border-radius:10px; padding:12px 14px; }}
.tl {{ color:var(--text-secondary); font-size:13px; }} .tv {{ font-size:28px; font-weight:600; margin:2px 0; }} .ts {{ color:var(--text-secondary); font-size:13px; }}
.grid2 {{ display:grid; grid-template-columns:repeat(auto-fit, minmax(420px, 1fr)); gap:12px; }}
@media (max-width:480px) {{ .grid2 {{ grid-template-columns:1fr; }} }}
.card {{ background:var(--surface-1); border-radius:12px; padding:14px; }}
.chart svg {{ width:100%; height:auto; display:block; }}
.grid {{ stroke:var(--grid); stroke-width:1; }}
.tick {{ fill:var(--text-secondary); font-size:12px; }}
.val, .endlabel {{ fill:var(--text-primary); font-size:12px; }}
.s1 {{ fill:var(--series-1); }} .s2 {{ fill:var(--series-2); }} .s3 {{ fill:var(--series-3); }}
.line {{ stroke-width:2; fill:none; }} .line.s1 {{ stroke:var(--series-1); }} .line.s2 {{ stroke:var(--series-2); }} .line.s3 {{ stroke:var(--series-3); }}
.dot {{ stroke:var(--surface-1); stroke-width:2; }}
[data-tip] {{ cursor:pointer; }} [data-tip]:hover {{ opacity:.8; }}
.legend {{ display:flex; flex-wrap:wrap; gap:12px; color:var(--text-secondary); font-size:13px; margin-bottom:4px; }}
.sw {{ display:inline-block; width:10px; height:10px; border-radius:3px; margin-right:6px; vertical-align:-1px; }}
i.s1 {{ background:var(--series-1); }} i.s2 {{ background:var(--series-2); }} i.s3 {{ background:var(--series-3); }}
details {{ margin-top:8px; }} summary {{ color:var(--text-secondary); cursor:pointer; }}
.tablewrap {{ overflow-x:auto; }}
table {{ border-collapse:collapse; width:100%; font-size:13px; margin-top:6px; }}
th, td {{ text-align:left; padding:6px 8px; border-bottom:1px solid var(--grid); white-space:nowrap; }}
th {{ color:var(--text-secondary); font-weight:600; }}
caption {{ text-align:left; color:var(--text-secondary); padding-bottom:4px; }}
#tip {{ position:fixed; pointer-events:none; background:var(--text-primary); color:var(--surface-1);
  padding:4px 8px; border-radius:6px; font-size:12px; display:none; z-index:9; }}
</style></head>
<body><div class="viz-root"><div class="wrap">
<h1>Fraud monitoring dashboard</h1>
<p class="sub">Data as of {AS_OF}. All data is fake, generated for a portfolio project.</p>

<h2>Needs attention</h2>
<ul class="attention">{attention_html}</ul>

<h2>This month at a glance</h2>
<div class="tiles">{tiles_html}</div>

<h2>Account activity (transactions)</h2>
<div class="grid2">{c1}{c2}</div>
<section class="card" style="margin-top:12px">
  <h3>Transaction rule performance</h3>
  <p class="sub">Precision: share of alerts that were real fraud. Recall: share of the targeted fraud the rule caught.</p>
  {table(perf_h, perf)}
</section>

<h2>Applications (from project 1)</h2>
<div class="grid2">{c3}
<section class="card"><h3>Score cutoff trade-off</h3>
<p class="sub">A higher cutoff bothers fewer good applicants but lets more fraud through.</p>
{table(cut_h, cuts)}</section></div>
<section class="card" style="margin-top:12px"><h3>Application rule performance</h3>
{table(ob_rules_h, ob_rules)}</section>

<p class="note">Built with Python and SQLite by build_dashboard.py. Hover or tap a bar or point for its value.</p>
</div><div id="tip"></div></div>
<script>
const tip = document.getElementById('tip');
document.querySelectorAll('[data-tip]').forEach(el => {{
  const show = e => {{ tip.textContent = el.dataset.tip; tip.style.display = 'block';
    const p = e.touches ? e.touches[0] : e; tip.style.left = (p.clientX + 12) + 'px'; tip.style.top = (p.clientY - 28) + 'px'; }};
  el.addEventListener('mousemove', show); el.addEventListener('touchstart', show, {{passive:true}});
  el.addEventListener('mouseleave', () => tip.style.display = 'none');
}});
</script>
</body></html>"""
    with open(OUT, "w") as f:
        f.write(page)
    print(f"Saved {OUT}")


if __name__ == "__main__":
    build()
