# SEO Audit Tool

**Business question:** a small business wants more visitors from Google but can't afford an agency or a £100-a-month SEO tool. Which technical problems on its website are costing it search traffic, and which should it fix first?

**Answer:** point this tool at a website. It crawls every page it can reach, runs 26 checks, and writes a report a marketer can act on: a health score, a "fix these first" list, and for every problem *why it matters* and *how to fix it*, in plain English.

![SEO audit report for the demo site](docs/report.png)

*The report above is from the bundled demo site, a made-up coffee shop with planted problems. Open the full report: [docs/demo-report.html](docs/demo-report.html) (download it and open it in a browser), or the CSV: [docs/demo-report.csv](docs/demo-report.csv).*

## Quick start

```bash
pip install -r requirements.txt
python -m seo_audit https://your-site.com
```

It writes `reports/your-site.com.html` and `reports/your-site.com.csv` and prints a summary:

```
Crawling http://localhost:8001/ (up to 100 pages) ...
Score 89/100 · 12 pages · 4 errors, 14 warnings, 10 notices
  fix first: Links to a broken page (1 pages)
  fix first: Page returns an error (1 pages)
  fix first: Missing page title (1 pages)
```

| Option | What it does |
|---|---|
| `--max-pages 300` | Crawl more pages (default 100) |
| `--delay 1` | Seconds between requests, to be polite to the server (default 0.5) |
| `--pagespeed` | Also get Google's PageSpeed score for the home page (set `PAGESPEED_API_KEY` for a higher free quota) |
| `--ignore-robots` | Crawl pages that robots.txt blocks. Only use this on your own site |
| `--out folder` | Where to save the report (default `reports/`) |

**Try it on the demo site:**

```bash
python demo-site/serve.py            # serves the demo coffee shop on http://localhost:8001
python -m seo_audit http://localhost:8001/ --delay 0
```

## What it checks

| Area | Checks | Why a marketer cares |
|---|---|---|
| **Broken pages and links** | Pages returning errors (404, 500), internal links to them, redirect chains, links that go through a redirect | Dead ends lose visitors and waste the value of links pointing at the site |
| **How the page looks in Google** | Missing, too long, too short or duplicate titles; missing, wrongly sized or duplicate meta descriptions | The title and description are the ad you get for free in search results; they drive click-through |
| **Page structure** | Missing or multiple H1s, skipped heading levels, thin content (under 250 words) | Tells search engines what the page is about and whether it's worth ranking |
| **Indexing** | `noindex` tags, missing or conflicting canonical tags, missing sitemap.xml and robots.txt | A single stray `noindex` can remove a page from Google entirely |
| **Mobile and accessibility** | Missing viewport tag, missing language, images without alt text | Google ranks the mobile version of a page; alt text is how images appear in image search |
| **Social sharing** | Missing Open Graph tags | Links shared on LinkedIn or WhatsApp show no image or a poor title |
| **Speed** | Slow server response (over 1 second), HTML over 1 MB, optional Google PageSpeed score | Slow pages lose visitors and rank lower |

Every check has a severity: **error** (fix now, costs 15 points), **warning** (fix soon, 5 points) or **notice** (nice to have, 1 point). Each page starts at 100, and the site score is the average across pages. "Fix these first" lists the most severe problems, then the ones that would raise the score most.

## What it found on the demo site

The demo site is a 10-page coffee shop with typical small-business problems. The audit scored it **89 / 100** and found all of them:

- The home page links to an **old menu page that no longer exists** (404).
- A Christmas opening-hours blog post from 2019 has **no title, no H1 and 8 words**: an old page that should be updated or removed.
- The **subscriptions page is set to noindex**, so the page that makes recurring revenue can't appear in Google.
- **Five pages share the same meta description**, so their search snippets look identical.
- The decaf product page title is **82 characters**, so Google will cut it off.
- Two shop images have **no alt text**, the about page has **no mobile viewport**, and `/press` goes through a **two-hop redirect chain**.

## How it works

1. **Crawl** ([`seo_audit/crawler.py`](seo_audit/crawler.py)): starts at the URL given, follows every link on the same site, breadth first, up to `--max-pages`. It reads robots.txt and skips what it disallows, waits between requests, identifies itself with a clear user agent, and treats `/page`, `/page/` and `/page#section` as the same page.
2. **Check** ([`seo_audit/checks.py`](seo_audit/checks.py)): parses each page's HTML with BeautifulSoup and runs the page checks, then the site-wide ones (duplicate titles and descriptions, broken links). Each rule carries its own severity, "why it matters" and "how to fix" text. A redirected URL is judged only as a redirect; its content is checked once at its final address.
3. **Score and report** ([`seo_audit/audit.py`](seo_audit/audit.py), [`seo_audit/report.py`](seo_audit/report.py)): scores each page, ranks fixes and writes a single self-contained HTML file (it works offline and can be emailed to a client) plus a CSV for spreadsheets.
4. **PageSpeed** ([`seo_audit/pagespeed.py`](seo_audit/pagespeed.py), optional): calls Google's free PageSpeed Insights API and adds the mobile performance score, Largest Contentful Paint, Cumulative Layout Shift and Total Blocking Time.

## Tests

```bash
pytest
```

17 tests. Unit tests feed small HTML snippets to each check (a clean page must have zero issues; a bare page must trip every basic check; empty `alt=""` on decorative images is allowed but a missing alt is not). End-to-end tests start the demo site on a random port, crawl it, and confirm the audit finds every planted problem, doesn't double-count the redirected page, gives the one clean page 100, and writes both reports.

## Limits

- It reads the HTML the server sends. Sites that build their pages with JavaScript in the browser may look emptier than they are.
- It checks internal links only, not links to other sites.
- The thresholds (60-character titles, 160-character descriptions, 250 words) are common industry guidelines, not official Google rules. They're constants at the top of `checks.py` and easy to change.

## Tools

Python, requests, BeautifulSoup, Jinja2, Google PageSpeed Insights API, pytest.
