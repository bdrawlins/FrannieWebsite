#!/usr/bin/env python3
"""Check the deployed site the way visitors and crawlers reach it.

Read-only: it fetches public pages, assets, the generated browser config, and
the booking calendar's availability (booked dates only). It never submits the
booking form or calls any Apps Script action that writes.

    python3 scripts/check_live.py

The Live check GitHub workflow runs this every week.
"""

from __future__ import annotations

import json
import re
import sys
import urllib.request
from datetime import date, timedelta
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urljoin

from check_seo import EXPECTED_CANONICALS, PageParser, fail

SITE = "https://frannietheclown.net"
PAGES = {"/": "index.html", "/about.html": "about.html"}
# Browser config the booking flow cannot work without. Values are public once
# deployed, but only their presence is reported.
REQUIRED_CONFIG = [
    "APPS_SCRIPT_WEB_APP_URL",
    "FORMSPARK_FORM_URL",
    "PUBLIC_CALENDAR_ID",
    "CONTACT_PHONE_TEL",
    "TIME_ZONE",
]
USER_AGENT = "FrannieWebsite-LiveCheck/1.0"


def fetch(url: str, method: str = "GET") -> tuple[int, bytes]:
    request = urllib.request.Request(url, method=method, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return response.status, response.read() if method == "GET" else b""
    except HTTPError as error:
        return error.code, b""
    except URLError as error:
        fail(f"{url}: {error.reason}")
        raise


def check_pages() -> set[str]:
    assets: set[str] = set()
    for path, source in PAGES.items():
        status, body = fetch(SITE + path)
        if status != 200:
            fail(f"{path}: HTTP {status}")
        parser = PageParser()
        parser.feed(body.decode("utf-8"))
        canonical = next(
            (a.get("href") for tag, a in parser.tags if tag == "link" and a.get("rel") == "canonical"),
            None,
        )
        if canonical != EXPECTED_CANONICALS[source]:
            fail(f"{path}: canonical is {canonical!r}")
        if not any(tag == "a" and a.get("href", "").startswith("tel:") for tag, a in parser.tags):
            fail(f"{path}: no phone link in the served HTML")
        for tag, attrs in parser.tags:
            refs = [attrs.get("src", ""), attrs.get("href", "") if tag == "link" else ""]
            for attr in ("srcset", "imagesrcset"):
                refs += [part.split()[0] for part in attrs.get(attr, "").split(",") if part.strip()]
            for ref in refs:
                if ref.startswith("assets/") or ref.startswith("/assets/"):
                    assets.add(urljoin(SITE + path, ref))
    for discovery in ("/robots.txt", "/sitemap.xml"):
        status, _ = fetch(SITE + discovery)
        if status != 200:
            fail(f"{discovery}: HTTP {status}")
    return assets


def check_assets(assets: set[str]) -> None:
    for url in sorted(assets):
        status, _ = fetch(url, method="HEAD")
        if status != 200:
            fail(f"{url}: HTTP {status}")


def check_booking() -> None:
    status, body = fetch(f"{SITE}/site-config.js")
    if status != 200:
        fail(f"site-config.js: HTTP {status}")
    config = dict(re.findall(r'"([A-Z_]+)"\s*:\s*"([^"]*)"', body.decode("utf-8")))
    missing = [key for key in REQUIRED_CONFIG if not config.get(key)]
    if missing:
        fail(f"site-config.js is missing values for: {', '.join(missing)}")

    start = date.today()
    query = urlencode({"action": "availability", "start": start.isoformat(), "end": (start + timedelta(days=32)).isoformat()})
    web_app = config["APPS_SCRIPT_WEB_APP_URL"]
    status, body = fetch(f"{web_app}{'&' if '?' in web_app else '?'}{query}")
    if status != 200:
        fail(f"booking availability: HTTP {status}")
    try:
        payload = json.loads(body)
    except json.JSONDecodeError:
        fail("booking availability did not return JSON")
    if not isinstance(payload.get("bookedDates"), list) or not payload.get("start"):
        fail("booking availability returned an unexpected shape")


def main() -> int:
    try:
        assets = check_pages()
        check_assets(assets)
        check_booking()
    except AssertionError as error:
        print(f"Live check failed: {error}", file=sys.stderr)
        return 1
    print(f"Live check passed for {SITE}: pages {len(PAGES)}, assets {len(assets)}, booking availability ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
