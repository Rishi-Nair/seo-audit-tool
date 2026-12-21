"""End to end: crawl the bundled demo site and check the audit finds its planted problems."""

import importlib.util
import threading
from collections import defaultdict
from pathlib import Path

import pytest

from seo_audit.audit import run_audit
from seo_audit.pagespeed import summarise
from seo_audit.report import write_csv, write_html

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("serve", ROOT / "demo-site" / "serve.py")
serve = importlib.util.module_from_spec(spec)
spec.loader.exec_module(serve)


@pytest.fixture(scope="module")
def result():
    server = serve.make_server(0)
    port = server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield run_audit(f"http://127.0.0.1:{port}/", delay=0), port
    finally:
        server.shutdown()


def found(res):
    out = defaultdict(set)
    for i in res.issues:
        out[i.code].add(i.url.split(":", 2)[2].split("/", 1)[1] if "/" in i.url.split(":", 2)[2] else "")
    return out


def test_crawls_every_linked_page(result):
    res, _ = result
    paths = {p.url.rsplit(":", 1)[1].split("/", 1)[1] for p in res.pages}
    assert {"", "shop", "shop/house-blend", "shop/decaf", "subscriptions", "blog", "blog/brew-guide",
            "blog/2019-christmas-hours", "about", "contact", "old-menu", "press"} <= paths


def test_finds_planted_problems(result):
    res, _ = result
    f = found(res)
    assert "old-menu" in f["http_error"]
    assert "" in f["broken_link"]                       # the home page links to /old-menu
    assert "press" in f["redirect_chain"]
    assert "blog/2019-christmas-hours" in f["title_missing"]
    assert "shop/decaf" in f["title_long"]
    assert "shop/house-blend" in f["h1_multiple"]
    assert "shop" in f["img_alt"]
    assert "subscriptions" in f["noindex"]
    assert "about" in f["viewport_missing"]
    assert "contact" in f["canonical_other"]
    assert len(f["desc_duplicate"]) >= 4
    assert "no_sitemap" in {i.code for i in res.issues}
    assert "no_robots" not in {i.code for i in res.issues}


def test_clean_page_scores_100(result):
    res, port = result
    assert res.scores[f"http://127.0.0.1:{port}/blog/brew-guide"] == 100


def test_redirected_url_is_not_double_counted(result):
    res, _ = result
    press = {i.code for i in res.issues if i.url.endswith("/press")}
    assert press == {"redirect_chain"}


def test_reports_are_written(result, tmp_path):
    res, _ = result
    write_html(res, tmp_path / "r.html")
    write_csv(res, tmp_path / "r.csv")
    html = (tmp_path / "r.html").read_text()
    assert "Site health score" in html and "Fix these first" in html
    lines = (tmp_path / "r.csv").read_text().strip().splitlines()
    assert len(lines) == len(res.issues) + 1


def test_pagespeed_summary():
    payload = {"lighthouseResult": {
        "categories": {"performance": {"score": 0.87}},
        "audits": {"largest-contentful-paint": {"numericValue": 2140.6},
                   "cumulative-layout-shift": {"numericValue": 0.0412},
                   "total-blocking-time": {"numericValue": 180.2}}}}
    assert summarise(payload) == {"performance": 87, "lcp_ms": 2141, "cls": 0.041, "tbt_ms": 180}
