"""Optional: Google PageSpeed Insights scores for a URL (free API, key optional)."""

from __future__ import annotations

import os

import requests

API = "https://www.googleapis.com/pagespeedonline/v5/runPagespeed"


def summarise(payload: dict) -> dict:
    """Pull the headline numbers out of a PageSpeed Insights API response."""
    lh = payload.get("lighthouseResult", {})
    audits = lh.get("audits", {})
    score = lh.get("categories", {}).get("performance", {}).get("score")

    def ms(key):
        v = audits.get(key, {}).get("numericValue")
        return round(v) if v is not None else None

    return {
        "performance": round(score * 100) if score is not None else None,
        "lcp_ms": ms("largest-contentful-paint"),
        "cls": round(audits.get("cumulative-layout-shift", {}).get("numericValue", 0), 3)
        if "cumulative-layout-shift" in audits else None,
        "tbt_ms": ms("total-blocking-time"),
    }


def run(url: str, strategy: str = "mobile", timeout: float = 90) -> dict:
    params = {"url": url, "strategy": strategy, "category": "performance"}
    key = os.environ.get("PAGESPEED_API_KEY")
    if key:
        params["key"] = key
    resp = requests.get(API, params=params, timeout=timeout)
    resp.raise_for_status()
    return summarise(resp.json())
