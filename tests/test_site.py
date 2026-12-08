"""Static checks on the pages, so the Content-Security-Policy and the deployment stay in step."""

import glob
import os
import re

from conftest import ROOT

PAGES = sorted(glob.glob(os.path.join(ROOT, "site", "*.html")))


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def test_pages_exist():
    names = {os.path.basename(p) for p in PAGES}
    assert {"index.html", "canada.html", "api-docs.html"} <= names


def test_no_inline_scripts_or_handlers():
    # The CSP allows scripts only from this site and cdn.plot.ly, so inline code would silently not run.
    for page in PAGES:
        html = read(page)
        assert not re.search(r"\son[a-z]+\s*=", html, re.I), f"inline event handler in {page}"
        assert not re.search(r"<script(?![^>]*\bsrc=)[^>]*>", html, re.I), f"inline <script> in {page}"


def test_third_party_scripts_have_integrity():
    for page in PAGES:
        for tag in re.findall(r"<script[^>]+src=\"https?://[^>]+>", read(page)):
            assert "integrity=" in tag and 'crossorigin="anonymous"' in tag, f"{page}: {tag}"


def test_every_page_links_every_page():
    for page in PAGES:
        html = read(page)
        for target in ("index.html", "canada.html", "api-docs.html"):
            assert f'href="{target}"' in html, f"{page} doesn't link {target}"


def test_every_page_has_the_same_csp():
    # GitHub Pages can't send headers, so the policy lives in a <meta> tag on each page.
    policies = {re.search(r'http-equiv="Content-Security-Policy" content="([^"]+)"', read(p)).group(1) for p in PAGES}
    assert len(policies) == 1
    policy = policies.pop()
    assert "script-src 'self' https://cdn.plot.ly;" in policy and "'unsafe-eval'" not in policy
