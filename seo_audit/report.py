"""Write the audit as a self-contained HTML report and a CSV of every issue."""

from __future__ import annotations

import csv
from pathlib import Path

from jinja2 import Environment

from .audit import AuditResult

TEMPLATE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>SEO audit: {{ r.start_url }}</title>
<style>
:root { --bg:#f6f6f4; --s:#fff; --b:#e3e3df; --t:#191919; --t2:#666; --err:#c92a2a; --warn:#b26a00; --note:#257de0; --good:#008a17; }
@media (prefers-color-scheme: dark) { :root { --bg:#111; --s:#191919; --b:#2c2c2c; --t:#efefef; --t2:#9c9c9c; --err:#eb6263; --warn:#d28e05; --note:#338ced; --good:#0aac23; } }
* { box-sizing:border-box; }
body { margin:0; font-family:system-ui,-apple-system,"Segoe UI",Roboto,sans-serif; background:var(--bg); color:var(--t); line-height:1.5; }
.wrap { max-width:1080px; margin:0 auto; padding:24px 20px 48px; }
h1 { font-size:1.6rem; margin:0; } h2 { font-size:1.15rem; margin:0 0 10px; }
.sub { color:var(--t2); margin:2px 0 20px; }
.cards { display:grid; grid-template-columns:repeat(auto-fit,minmax(150px,1fr)); gap:12px; margin-bottom:20px; }
.card { background:var(--s); border:1px solid var(--b); border-radius:10px; padding:14px 16px; }
.card .l { color:var(--t2); font-size:.85rem; } .card .v { font-size:1.7rem; font-weight:650; font-variant-numeric:tabular-nums; }
.panel { background:var(--s); border:1px solid var(--b); border-radius:10px; padding:18px 20px; margin-bottom:20px; }
.score { display:flex; align-items:center; gap:18px; }
.ring { width:86px; height:86px; }
.ring text { font-size:26px; font-weight:700; fill:var(--t); }
.sev { display:inline-block; font-size:.75rem; font-weight:650; padding:1px 8px; border-radius:999px; border:1px solid currentColor; text-transform:uppercase; letter-spacing:.03em; }
.sev.error { color:var(--err); } .sev.warning { color:var(--warn); } .sev.notice { color:var(--note); }
table { width:100%; border-collapse:collapse; font-size:.92rem; }
th,td { text-align:left; padding:8px; border-bottom:1px solid var(--b); vertical-align:top; }
th { color:var(--t2); font-size:.8rem; font-weight:600; }
td.n { text-align:right; font-variant-numeric:tabular-nums; }
details { border-top:1px solid var(--b); padding:10px 0; }
details:first-of-type { border-top:none; }
summary { cursor:pointer; display:flex; gap:10px; align-items:baseline; flex-wrap:wrap; }
summary .t { font-weight:600; } summary .c { color:var(--t2); margin-left:auto; font-variant-numeric:tabular-nums; }
.why { margin:8px 0 4px; } .fix { margin:0 0 8px; color:var(--t2); }
.urls { font-size:.85rem; margin:0; padding-left:18px; color:var(--t2); word-break:break-all; }
.urls b { color:var(--t); font-weight:500; }
ol.fixes { margin:0; padding-left:20px; } ol.fixes li { margin:4px 0; }
.bar { height:8px; border-radius:4px; background:var(--b); overflow:hidden; } .bar span { display:block; height:100%; }
footer { color:var(--t2); font-size:.85rem; }
a { color:var(--note); }
</style>
</head>
<body><div class="wrap">
<h1>SEO audit</h1>
<p class="sub"><a href="{{ r.start_url }}">{{ r.start_url }}</a> · {{ r.pages|length }} pages crawled · {{ r.finished }}</p>

<div class="panel score">
  <svg class="ring" viewBox="0 0 100 100" role="img" aria-label="Site score {{ r.site_score }} out of 100">
    <circle cx="50" cy="50" r="42" fill="none" stroke="var(--b)" stroke-width="10"/>
    <circle cx="50" cy="50" r="42" fill="none" stroke="{{ score_colour }}" stroke-width="10" stroke-linecap="round"
      stroke-dasharray="{{ (r.site_score / 100 * 263.9)|round(1) }} 263.9" transform="rotate(-90 50 50)"/>
    <text x="50" y="59" text-anchor="middle">{{ r.site_score }}</text>
  </svg>
  <div>
    <h2 style="margin:0">Site health score: {{ r.site_score }} / 100</h2>
    <div class="sub" style="margin:0">Average of every page's score. A page starts at 100 and loses 15 points per error, 5 per warning and 1 per notice.</div>
  </div>
</div>

<div class="cards">
  <div class="card"><div class="l">Pages crawled</div><div class="v">{{ r.pages|length }}</div></div>
  <div class="card"><div class="l"><span class="sev error">Errors</span></div><div class="v">{{ counts.get('error', 0) }}</div></div>
  <div class="card"><div class="l"><span class="sev warning">Warnings</span></div><div class="v">{{ counts.get('warning', 0) }}</div></div>
  <div class="card"><div class="l"><span class="sev notice">Notices</span></div><div class="v">{{ counts.get('notice', 0) }}</div></div>
  {% if r.pagespeed %}<div class="card"><div class="l">PageSpeed (mobile)</div><div class="v">{{ r.pagespeed.performance }}</div></div>{% endif %}
</div>

{% if fixes %}
<div class="panel">
  <h2>Fix these first</h2>
  <ol class="fixes">
  {% for rule, n_pages, gain in fixes %}
    <li><span class="sev {{ rule.severity }}">{{ rule.severity }}</span> <b>{{ rule.title }}</b> on {{ n_pages }} page{{ '' if n_pages == 1 else 's' }}. {{ rule.fix }}</li>
  {% endfor %}
  </ol>
</div>
{% endif %}

<div class="panel">
  <h2>All issues</h2>
  {% for rule, issues in groups %}
  <details{% if rule.severity == 'error' %} open{% endif %}>
    <summary><span class="sev {{ rule.severity }}">{{ rule.severity }}</span><span class="t">{{ rule.title }}</span><span class="c">{{ issues|length }} page{{ '' if issues|length == 1 else 's' }}</span></summary>
    <p class="why"><b>Why it matters:</b> {{ rule.why }}</p>
    <p class="fix"><b>How to fix:</b> {{ rule.fix }}</p>
    <ul class="urls">{% for i in issues[:25] %}<li><b>{{ i.url }}</b>{% if i.detail %} · {{ i.detail }}{% endif %}</li>{% endfor %}
    {% if issues|length > 25 %}<li>… and {{ issues|length - 25 }} more in the CSV</li>{% endif %}</ul>
  </details>
  {% else %}<p>No issues found.</p>{% endfor %}
</div>

<div class="panel">
  <h2>Pages, worst first</h2>
  <table>
    <thead><tr><th>Page</th><th>Status</th><th>Issues</th><th style="width:160px">Score</th></tr></thead>
    <tbody>
    {% for url, score, status, n in page_rows %}
      <tr><td style="word-break:break-all">{{ url }}</td><td class="n">{{ status }}</td><td class="n">{{ n }}</td>
      <td><div style="display:flex;gap:8px;align-items:center"><div class="bar" style="flex:1"><span style="width:{{ score }}%;background:{{ colour(score) }}"></span></div><span style="font-variant-numeric:tabular-nums;width:2.2em;text-align:right">{{ score }}</span></div></td></tr>
    {% endfor %}
    </tbody>
  </table>
</div>
{% if r.skipped_by_robots %}<p class="sub">{{ r.skipped_by_robots|length }} URL(s) skipped because robots.txt disallows them.</p>{% endif %}
<footer>Made with <a href="https://github.com/Rishi-Nair/seo-audit-tool">seo-audit-tool</a>.</footer>
</div></body></html>
"""


def _colour(score: int) -> str:
    return "var(--good)" if score >= 80 else "var(--warn)" if score >= 50 else "var(--err)"


def write_html(result: AuditResult, path: Path) -> None:
    per_page_count = {}
    for i in result.issues:
        per_page_count[i.url] = per_page_count.get(i.url, 0) + 1
    status = {p.url: p.status for p in result.pages}
    rows = sorted(((u, s, status.get(u, ""), per_page_count.get(u, 0)) for u, s in result.scores.items()),
                  key=lambda r: (r[1], r[0]))
    html = Environment(autoescape=True).from_string(TEMPLATE).render(
        r=result, counts=result.counts(), groups=result.by_rule(), fixes=result.top_fixes(),
        page_rows=rows, colour=_colour, score_colour=_colour(result.site_score))
    path.write_text(html, encoding="utf-8")


def write_csv(result: AuditResult, path: Path) -> None:
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["severity", "issue", "url", "detail", "how_to_fix"])
        for rule, issues in result.by_rule():
            for i in issues:
                w.writerow([rule.severity, rule.title, i.url, i.detail, rule.fix])
