"""
SEO checks. Each check looks at one crawled page (or the whole site) and
returns Issues. Every issue type carries a plain-English "why it matters" and
"how to fix" so the report makes sense to a marketer, not just a developer.
"""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass

from bs4 import BeautifulSoup

from urllib.parse import urljoin

from .crawler import Page, normalise

ERROR, WARNING, NOTICE = "error", "warning", "notice"
PENALTY = {ERROR: 15, WARNING: 5, NOTICE: 1}

TITLE_MIN, TITLE_MAX = 30, 60
DESC_MIN, DESC_MAX = 70, 160
THIN_WORDS = 250
SLOW_SECONDS = 1.0
HEAVY_BYTES = 1_000_000


@dataclass(frozen=True)
class Rule:
    code: str
    severity: str
    title: str
    why: str
    fix: str


RULES = {r.code: r for r in [
    Rule("http_error", ERROR, "Page returns an error",
         "Visitors and search engines hit a dead end, and links pointing here waste their value.",
         "Restore the page, or redirect (301) it to the closest live page and update links to it."),
    Rule("broken_link", ERROR, "Links to a broken page",
         "Broken links frustrate visitors and tell search engines the site is poorly maintained.",
         "Update or remove the link."),
    Rule("redirect_chain", WARNING, "Redirect chain (more than one hop)",
         "Each hop slows the page and leaks some ranking value.",
         "Point the link straight at the final URL."),
    Rule("redirected", NOTICE, "Internal link goes through a redirect",
         "An extra round-trip for every visitor and crawler.",
         "Update internal links to the final URL."),
    Rule("title_missing", ERROR, "Missing page title",
         "The title is the blue headline in Google results. Without one Google makes one up.",
         "Add a unique <title> of 30-60 characters that names the page's topic and the brand."),
    Rule("title_long", WARNING, "Title too long (over 60 characters)",
         "Google cuts it off with \"...\", often hiding the most persuasive words.",
         "Shorten it and put the main keyword first."),
    Rule("title_short", NOTICE, "Title too short (under 30 characters)",
         "A wasted chance to tell searchers what the page offers.",
         "Add the benefit or the brand name."),
    Rule("title_duplicate", WARNING, "Title used on more than one page",
         "Search engines can't tell the pages apart and may show the wrong one.",
         "Give every page its own title."),
    Rule("desc_missing", WARNING, "Missing meta description",
         "Google shows a random snippet instead of your pitch, which usually lowers click-through.",
         "Write a 70-160 character summary with a reason to click."),
    Rule("desc_length", NOTICE, "Meta description too short or too long",
         "Too short wastes the space; too long gets cut off.",
         "Aim for 70-160 characters."),
    Rule("desc_duplicate", WARNING, "Meta description used on more than one page",
         "Identical snippets make results look interchangeable.",
         "Write a unique description per page."),
    Rule("h1_missing", ERROR, "No H1 heading",
         "The H1 tells readers and search engines what the page is about.",
         "Add one H1 that matches the page's main topic."),
    Rule("h1_multiple", WARNING, "More than one H1 heading",
         "Blurs what the page's main topic is.",
         "Keep one H1 and turn the others into H2s."),
    Rule("heading_skip", NOTICE, "Heading levels skipped (e.g. H2 to H4)",
         "Makes the page harder to scan and harder for screen readers.",
         "Use heading levels in order."),
    Rule("img_alt", WARNING, "Images without alt text",
         "Alt text is how images show up in image search and how blind visitors know what's there.",
         "Describe each meaningful image in a short alt attribute."),
    Rule("noindex", WARNING, "Page is set to noindex",
         "Search engines are told not to show this page at all.",
         "Remove the noindex tag if the page should get search traffic."),
    Rule("canonical_missing", NOTICE, "No canonical tag",
         "Without it, URL variants (tracking parameters, http/https) can split ranking signals.",
         "Add <link rel=\"canonical\"> pointing to the page's preferred URL."),
    Rule("canonical_other", NOTICE, "Canonical points to a different URL",
         "Search engines are told to rank another URL instead of this one. Fine if intended.",
         "Check that this is deliberate."),
    Rule("viewport_missing", WARNING, "Not set up for mobile (no viewport tag)",
         "Google ranks the mobile version of a page. Without a viewport tag it renders as a tiny desktop page.",
         "Add <meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">."),
    Rule("lang_missing", NOTICE, "No language declared",
         "Helps search engines serve the page to the right country and language.",
         "Add lang=\"en\" (or the right language) to the <html> tag."),
    Rule("og_missing", NOTICE, "No social sharing tags (Open Graph)",
         "Links shared on LinkedIn, Facebook or WhatsApp show no image or a poor title.",
         "Add og:title, og:description and og:image."),
    Rule("thin_content", NOTICE, f"Thin content (under {THIN_WORDS} words)",
         "Pages with little text rarely rank for anything.",
         "Expand the page with useful detail, or merge it into a stronger page."),
    Rule("slow_response", WARNING, f"Slow server response (over {SLOW_SECONDS:.0f}s)",
         "Slow pages lose visitors and rank lower.",
         "Check hosting, caching and heavy server-side work."),
    Rule("heavy_page", NOTICE, "Large page (over 1 MB of HTML)",
         "Slow on mobile data.",
         "Remove inline data and unused code."),
    Rule("no_sitemap", WARNING, "No sitemap.xml",
         "A sitemap helps search engines find every page, especially new ones.",
         "Generate a sitemap.xml and submit it in Google Search Console."),
    Rule("no_robots", NOTICE, "No robots.txt",
         "Not required, but it is where you point crawlers to your sitemap.",
         "Add a robots.txt with a Sitemap: line."),
]}


@dataclass
class Issue:
    code: str
    url: str
    detail: str = ""

    @property
    def rule(self) -> Rule:
        return RULES[self.code]

    @property
    def severity(self) -> str:
        return self.rule.severity


@dataclass
class PageFacts:
    """What the checks read from a page's HTML."""
    title: str | None
    description: str | None
    h1s: list[str]
    heading_levels: list[int]
    images_without_alt: list[str]
    robots_meta: str
    canonical: str | None
    has_viewport: bool
    lang: str | None
    has_og: bool
    word_count: int


def parse(html: str) -> PageFacts:
    soup = BeautifulSoup(html, "lxml")
    title_tag = soup.find("title")
    title = title_tag.get_text(strip=True) if title_tag else None
    desc_tag = soup.find("meta", attrs={"name": re.compile("^description$", re.I)})
    desc = desc_tag.get("content", "").strip() if desc_tag else None
    robots = soup.find("meta", attrs={"name": re.compile("^robots$", re.I)})
    canonical = soup.find("link", rel=lambda v: v and "canonical" in v)
    html_tag = soup.find("html")
    images = [img.get("src", "") for img in soup.find_all("img")
              if not (img.get("alt") or "").strip() and img.get("alt") != ""]
    for tag in soup(["script", "style", "noscript"]):
        tag.decompose()
    body = soup.body or soup
    words = re.findall(r"\b\w+\b", body.get_text(" "))
    return PageFacts(
        title=title or None,
        description=desc or None,
        h1s=[h.get_text(strip=True) for h in soup.find_all("h1")],
        heading_levels=[int(h.name[1]) for h in soup.find_all(re.compile("^h[1-6]$"))],
        images_without_alt=images,
        robots_meta=(robots.get("content", "") if robots else "").lower(),
        canonical=canonical.get("href") if canonical else None,
        has_viewport=soup.find("meta", attrs={"name": "viewport"}) is not None,
        lang=(html_tag.get("lang") if html_tag else None) or None,
        has_og=soup.find("meta", attrs={"property": re.compile("^og:")}) is not None,
        word_count=len(words),
    )


def check_page(page: Page, facts: PageFacts | None) -> list[Issue]:
    url = page.url
    out: list[Issue] = []
    if page.status == 0 or page.status >= 400:
        out.append(Issue("http_error", url, page.error or f"HTTP {page.status}"))
        return out
    if len(page.redirects) > 1:
        out.append(Issue("redirect_chain", url, " → ".join(page.redirects + [page.final_url])))
    elif page.redirects:
        out.append(Issue("redirected", url, f"→ {page.final_url}"))
    if page.elapsed > SLOW_SECONDS:
        out.append(Issue("slow_response", url, f"{page.elapsed:.2f}s"))
    if page.size > HEAVY_BYTES:
        out.append(Issue("heavy_page", url, f"{page.size / 1e6:.1f} MB"))
    if facts is None:
        return out

    if not facts.title:
        out.append(Issue("title_missing", url))
    elif len(facts.title) > TITLE_MAX:
        out.append(Issue("title_long", url, f"{len(facts.title)} characters"))
    elif len(facts.title) < TITLE_MIN:
        out.append(Issue("title_short", url, f"{len(facts.title)} characters"))

    if not facts.description:
        out.append(Issue("desc_missing", url))
    elif not DESC_MIN <= len(facts.description) <= DESC_MAX:
        out.append(Issue("desc_length", url, f"{len(facts.description)} characters"))

    if not facts.h1s:
        out.append(Issue("h1_missing", url))
    elif len(facts.h1s) > 1:
        out.append(Issue("h1_multiple", url, f"{len(facts.h1s)} H1s"))
    for a, b in zip(facts.heading_levels, facts.heading_levels[1:]):
        if b > a + 1:
            out.append(Issue("heading_skip", url, f"H{a} → H{b}"))
            break

    if facts.images_without_alt:
        out.append(Issue("img_alt", url, f"{len(facts.images_without_alt)} image(s)"))
    if "noindex" in facts.robots_meta:
        out.append(Issue("noindex", url))
    if not facts.canonical:
        out.append(Issue("canonical_missing", url))
    else:
        if normalise(urljoin(page.final_url, facts.canonical)) != page.final_url:
            out.append(Issue("canonical_other", url, f"→ {facts.canonical}"))
    if not facts.has_viewport:
        out.append(Issue("viewport_missing", url))
    if not facts.lang:
        out.append(Issue("lang_missing", url))
    if not facts.has_og:
        out.append(Issue("og_missing", url))
    if facts.word_count < THIN_WORDS:
        out.append(Issue("thin_content", url, f"{facts.word_count} words"))
    return out


def check_duplicates(facts_by_url: dict[str, PageFacts]) -> list[Issue]:
    out = []
    for field, code in (("title", "title_duplicate"), ("description", "desc_duplicate")):
        groups = defaultdict(list)
        for url, f in facts_by_url.items():
            value = getattr(f, field)
            if value:
                groups[value.strip().lower()].append(url)
        for urls in groups.values():
            if len(urls) > 1:
                for u in urls:
                    out.append(Issue(code, u, f"shared with {len(urls) - 1} other page(s)"))
    return out


def check_broken_links(pages: list[Page]) -> list[Issue]:
    """Pages that link to an internal URL that returned an error."""
    broken = {p.url for p in pages if p.status == 0 or p.status >= 400}
    out = []
    for p in pages:
        bad = sorted({l for l in p.links if l in broken})
        if bad:
            out.append(Issue("broken_link", p.url, ", ".join(bad)))
    return out


def page_score(issues: list[Issue]) -> int:
    return max(0, 100 - sum(PENALTY[i.severity] for i in issues))
