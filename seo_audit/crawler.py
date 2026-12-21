"""A small, polite same-site crawler."""

from __future__ import annotations

import time
from collections import deque
from dataclasses import dataclass, field
from urllib import robotparser
from urllib.parse import urldefrag, urljoin, urlparse

import requests
from bs4 import BeautifulSoup

USER_AGENT = "seo-audit-tool/1.0 (+https://github.com/Rishi-Nair/seo-audit-tool)"
SKIP_EXTENSIONS = (".pdf", ".jpg", ".jpeg", ".png", ".gif", ".svg", ".webp", ".zip",
                   ".mp4", ".mp3", ".css", ".js", ".ico", ".xml", ".txt")


@dataclass
class Page:
    url: str                       # the URL we asked for
    final_url: str                 # where we ended up after redirects
    status: int                    # HTTP status of the final response (0 = request failed)
    redirects: list[str]           # each hop before the final URL
    elapsed: float                 # seconds to first byte of the final response
    size: int                      # bytes of the response body
    content_type: str
    html: str = ""
    links: list[str] = field(default_factory=list)   # internal links found on the page
    error: str = ""


def normalise(url: str) -> str:
    """Drop #fragments and a trailing slash on paths so the same page isn't crawled twice."""
    url, _ = urldefrag(url)
    p = urlparse(url)
    path = p.path or "/"
    if len(path) > 1 and path.endswith("/"):
        path = path[:-1]
    return p._replace(path=path, params="").geturl()


def same_site(url: str, root: str) -> bool:
    a, b = urlparse(url), urlparse(root)
    return a.scheme in ("http", "https") and a.netloc.lower() == b.netloc.lower()


def extract_links(html: str, base: str) -> list[str]:
    soup = BeautifulSoup(html, "lxml")
    out = []
    for a in soup.find_all("a", href=True):
        href = a["href"].strip()
        if href.startswith(("mailto:", "tel:", "javascript:", "#")):
            continue
        out.append(normalise(urljoin(base, href)))
    return out


class Crawler:
    def __init__(self, start_url: str, max_pages: int = 100, delay: float = 0.5,
                 timeout: float = 15.0, respect_robots: bool = True,
                 session: requests.Session | None = None):
        self.start = normalise(start_url)
        self.max_pages = max_pages
        self.delay = delay
        self.timeout = timeout
        self.session = session or requests.Session()
        self.session.headers["User-Agent"] = USER_AGENT
        self.robots = None
        if respect_robots:
            self.robots = robotparser.RobotFileParser()
            self.robots.set_url(urljoin(self.start, "/robots.txt"))
            try:
                resp = self.session.get(self.robots.url, timeout=self.timeout)
                self.robots.parse(resp.text.splitlines() if resp.ok else [])
            except requests.RequestException:
                self.robots.parse([])
        self.skipped_by_robots: list[str] = []

    def allowed(self, url: str) -> bool:
        return self.robots is None or self.robots.can_fetch(USER_AGENT, url)

    def fetch(self, url: str) -> Page:
        try:
            resp = self.session.get(url, timeout=self.timeout, allow_redirects=True)
        except requests.RequestException as exc:
            return Page(url, url, 0, [], 0.0, 0, "", error=type(exc).__name__)
        ctype = resp.headers.get("Content-Type", "")
        page = Page(
            url=url,
            final_url=normalise(resp.url),
            status=resp.status_code,
            redirects=[normalise(r.url) for r in resp.history],
            elapsed=resp.elapsed.total_seconds(),
            size=len(resp.content),
            content_type=ctype,
        )
        if "html" in ctype:
            page.html = resp.text
            page.links = [l for l in extract_links(resp.text, resp.url) if same_site(l, self.start)]
        return page

    def crawl(self) -> list[Page]:
        seen = {self.start}
        queue = deque([self.start])
        pages: list[Page] = []
        while queue and len(pages) < self.max_pages:
            url = queue.popleft()
            if not self.allowed(url):
                self.skipped_by_robots.append(url)
                continue
            page = self.fetch(url)
            pages.append(page)
            if page.redirects and page.final_url not in seen and same_site(page.final_url, self.start):
                # The content lives at the final URL: audit it there, not under the old address.
                seen.add(page.final_url)
                queue.append(page.final_url)
            for link in page.links:
                if link not in seen and not link.lower().endswith(SKIP_EXTENSIONS):
                    seen.add(link)
                    queue.append(link)
            if queue and self.delay:
                time.sleep(self.delay)
        return pages

    def site_file_exists(self, path: str) -> bool:
        try:
            r = self.session.get(urljoin(self.start, path), timeout=self.timeout)
            return r.status_code == 200
        except requests.RequestException:
            return False
