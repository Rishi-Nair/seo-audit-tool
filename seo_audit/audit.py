"""Run a crawl, apply every check, and summarise the result."""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timezone

from . import checks
from .checks import RULES, Issue, PENALTY
from .crawler import Crawler, Page


@dataclass
class AuditResult:
    start_url: str
    pages: list[Page]
    issues: list[Issue]
    scores: dict[str, int]
    skipped_by_robots: list[str] = field(default_factory=list)
    pagespeed: dict | None = None
    finished: str = field(default_factory=lambda: datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"))

    @property
    def site_score(self) -> int:
        return round(sum(self.scores.values()) / len(self.scores)) if self.scores else 0

    def counts(self) -> Counter:
        return Counter(i.severity for i in self.issues)

    def by_rule(self) -> list[tuple]:
        """(rule, issues) sorted by severity, then by how many pages are affected."""
        groups = defaultdict(list)
        for i in self.issues:
            groups[i.code].append(i)
        order = {checks.ERROR: 0, checks.WARNING: 1, checks.NOTICE: 2}
        return sorted(((RULES[c], g) for c, g in groups.items()),
                      key=lambda rg: (order[rg[0].severity], -len(rg[1])))

    def top_fixes(self, k: int = 5) -> list[tuple]:
        """Most severe problems first, then the ones that would raise the score most."""
        gain = {}
        for rule, issues in self.by_rule():
            if rule.code in ("no_sitemap", "no_robots"):
                continue
            gain[rule.code] = (rule, len({i.url for i in issues}), PENALTY[rule.severity] * len(issues))
        order = {checks.ERROR: 0, checks.WARNING: 1, checks.NOTICE: 2}
        return sorted(gain.values(), key=lambda t: (order[t[0].severity], -t[2]))[:k]


def analyse(pages: list[Page], has_sitemap: bool = True, has_robots: bool = True,
            start_url: str = "") -> AuditResult:
    # Content checks only for pages served at their own address; a redirected URL is
    # judged on the redirect alone, and its content is checked at the final URL.
    facts = {p.url: checks.parse(p.html) for p in pages
             if p.html and 200 <= p.status < 400 and not p.redirects}
    per_page: dict[str, list[Issue]] = {p.url: checks.check_page(p, facts.get(p.url)) for p in pages}
    for issue in checks.check_duplicates(facts) + checks.check_broken_links(pages):
        per_page[issue.url].append(issue)
    issues = [i for lst in per_page.values() for i in lst]
    root = start_url or (pages[0].url if pages else "")
    if not has_sitemap:
        issues.append(Issue("no_sitemap", root))
    if not has_robots:
        issues.append(Issue("no_robots", root))
    scores = {u: checks.page_score(lst) for u, lst in per_page.items()}
    return AuditResult(root, pages, issues, scores)


def run_audit(start_url: str, max_pages: int = 100, delay: float = 0.5,
              respect_robots: bool = True) -> AuditResult:
    crawler = Crawler(start_url, max_pages=max_pages, delay=delay, respect_robots=respect_robots)
    pages = crawler.crawl()
    result = analyse(pages,
                     has_sitemap=crawler.site_file_exists("/sitemap.xml"),
                     has_robots=crawler.site_file_exists("/robots.txt"),
                     start_url=crawler.start)
    result.skipped_by_robots = crawler.skipped_by_robots
    return result
