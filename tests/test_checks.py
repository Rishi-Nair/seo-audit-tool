from seo_audit import checks
from seo_audit.crawler import Page, normalise, extract_links

GOOD = """<!DOCTYPE html><html lang="en"><head>
<title>Freshly roasted coffee delivered | Northfield Coffee</title>
<meta name="description" content="Speciality coffee roasted every week and delivered to your door, with free UK delivery on every subscription.">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta property="og:title" content="Northfield Coffee">
<link rel="canonical" href="https://shop.test/">
</head><body><h1>Fresh coffee</h1><h2>Why us</h2><img src="a.jpg" alt="A bag of coffee"><img src="b.jpg" alt="">
<p>""" + "word " * 300 + "</p></body></html>"


def page(html, url="https://shop.test/", status=200, redirects=None):
    return Page(url, url if not redirects else "https://shop.test/final", status, redirects or [],
                0.2, len(html), "text/html", html)


def codes(html, **kw):
    p = page(html, **kw)
    return {i.code for i in checks.check_page(p, checks.parse(html) if html else None)}


def test_clean_page_has_no_issues():
    assert codes(GOOD) == set()


def test_missing_basics():
    html = "<html><head></head><body><p>hi</p><img src='x.png'></body></html>"
    assert codes(html) >= {"title_missing", "desc_missing", "h1_missing", "viewport_missing",
                           "lang_missing", "og_missing", "canonical_missing", "img_alt", "thin_content"}


def test_title_and_description_lengths():
    long = GOOD.replace("Freshly roasted coffee delivered | Northfield Coffee", "x" * 61)
    assert "title_long" in codes(long)
    short = GOOD.replace("Freshly roasted coffee delivered | Northfield Coffee", "Coffee")
    assert "title_short" in codes(short)
    assert "desc_length" in codes(GOOD.replace('content="Speciality', 'content="Short." data-x="'))


def test_headings():
    assert "h1_multiple" in codes(GOOD.replace("<h1>Fresh coffee</h1>", "<h1>A</h1><h1>B</h1>"))
    assert "heading_skip" in codes(GOOD.replace("<h2>Why us</h2>", "<h3>Why us</h3>"))


def test_empty_alt_is_fine_but_missing_alt_is_flagged():
    assert checks.parse(GOOD).images_without_alt == []
    assert len(checks.parse("<img src='a'><img src='b' alt=''><img src='c' alt=' '>").images_without_alt) == 2


def test_noindex_and_canonical():
    assert "noindex" in codes(GOOD.replace("<head>", '<head><meta name="robots" content="noindex, follow">'))
    assert "canonical_other" in codes(GOOD.replace('href="https://shop.test/"', 'href="https://shop.test/other"'))
    # a relative canonical to itself is fine
    assert "canonical_other" not in codes(GOOD.replace('href="https://shop.test/"', 'href="/"'))


def test_http_errors_and_redirects():
    assert codes("", status=404) == {"http_error"}
    assert "redirect_chain" in codes(GOOD, redirects=["https://shop.test/a", "https://shop.test/b"])
    assert "redirected" in codes(GOOD, redirects=["https://shop.test/a"])


def test_duplicates_across_pages():
    f = checks.parse(GOOD)
    issues = checks.check_duplicates({"https://shop.test/a": f, "https://shop.test/b": f})
    assert sorted(i.code for i in issues) == ["desc_duplicate", "desc_duplicate",
                                              "title_duplicate", "title_duplicate"]


def test_broken_links():
    home = page(GOOD)
    home.links = ["https://shop.test/gone", "https://shop.test/ok"]
    pages = [home, page("", url="https://shop.test/gone", status=404), page(GOOD, url="https://shop.test/ok")]
    issues = checks.check_broken_links(pages)
    assert [(i.code, i.url, i.detail) for i in issues] == [
        ("broken_link", "https://shop.test/", "https://shop.test/gone")]


def test_score():
    assert checks.page_score([]) == 100
    issues = [checks.Issue("title_missing", "u"), checks.Issue("desc_missing", "u"), checks.Issue("og_missing", "u")]
    assert checks.page_score(issues) == 100 - 15 - 5 - 1
    assert checks.page_score([checks.Issue("http_error", "u")] * 10) == 0


def test_url_handling():
    assert normalise("https://a.test/shop/#reviews") == "https://a.test/shop"
    assert normalise("https://a.test") == "https://a.test/"
    links = extract_links('<a href="/x#y">x</a><a href="mailto:a@b">m</a><a href="tel:1">t</a><a href="../z/">z</a>',
                          "https://a.test/shop/item")
    assert links == ["https://a.test/x", "https://a.test/z"]
