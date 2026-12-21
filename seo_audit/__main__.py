"""Command line: python -m seo_audit https://example.com"""

from __future__ import annotations

import argparse
from pathlib import Path
from urllib.parse import urlparse

from . import pagespeed
from .audit import run_audit
from .report import write_csv, write_html


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="seo_audit", description="Crawl a website and report technical SEO issues.")
    ap.add_argument("url", help="Start URL, e.g. https://example.com")
    ap.add_argument("--max-pages", type=int, default=100, help="Stop after this many pages (default 100)")
    ap.add_argument("--delay", type=float, default=0.5, help="Seconds between requests (default 0.5)")
    ap.add_argument("--out", default="reports", help="Folder for the report (default reports/)")
    ap.add_argument("--ignore-robots", action="store_true", help="Crawl pages robots.txt disallows (only on your own site)")
    ap.add_argument("--pagespeed", action="store_true", help="Also fetch Google PageSpeed scores for the start page")
    args = ap.parse_args(argv)

    print(f"Crawling {args.url} (up to {args.max_pages} pages) ...")
    result = run_audit(args.url, max_pages=args.max_pages, delay=args.delay,
                       respect_robots=not args.ignore_robots)
    if args.pagespeed:
        try:
            result.pagespeed = pagespeed.run(result.start_url)
        except Exception as exc:  # network, quota: the audit is still useful without it
            print(f"PageSpeed skipped: {exc}")

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    stem = urlparse(result.start_url).netloc.replace(":", "_") or "site"
    html, csv_path = out / f"{stem}.html", out / f"{stem}.csv"
    write_html(result, html)
    write_csv(result, csv_path)

    c = result.counts()
    print(f"Score {result.site_score}/100 · {len(result.pages)} pages · "
          f"{c.get('error', 0)} errors, {c.get('warning', 0)} warnings, {c.get('notice', 0)} notices")
    for rule, n_pages, _ in result.top_fixes(3):
        print(f"  fix first: {rule.title} ({n_pages} pages)")
    print(f"Report: {html}\nCSV:    {csv_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
