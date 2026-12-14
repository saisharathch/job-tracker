"""Generate public company pages and homepage metadata for the verified production Pages origin.

Indexing is explicitly opt-in. No fabricated JobPosting markup, per-job sitemap
entries, or third-party tracking scripts. No private storage is accessed.
"""
import os
from scripts.public_company_pages import generate, sitemap, company_path
from html import escape
from pathlib import Path
from scripts.check_public_build import ROOT
from scripts.public_deployment import SUBDOMAIN_RE


def prepare(root: Path, url: str, indexing: bool):
    if not isinstance(url, str) or not url.startswith("https://") or not SUBDOMAIN_RE.fullmatch(url[8:]):
        raise ValueError("Unexpected public Pages origin")
    html = root / "index.html"
    body = html.read_text(encoding="utf-8")
    marker = '<meta name="robots" content="noindex,nofollow"/>'
    if body.count(marker) != 1 or body.count("</head>") != 1:
        raise ValueError("Public metadata template mismatch")
    entries = generate(root, body, url, indexing)
    # Crawlable directory links also work with JavaScript disabled.
    fallback = '<main><h1>Official company career pages</h1><ul>' + ''.join(
        f'<li><a href="{company_path(key)}">{escape(entry["name"])}</a></li>' for key, entry in entries) + '</ul></main>'
    body = body.replace('<div id="root"></div>', '<div id="root">' + fallback + '</div>')
    if indexing:
        body = body.replace(marker, '<meta name="robots" content="index,follow"/>')
        body = body.replace("</head>", f'<link rel="canonical" href="{url}/"/>'
                            f'<meta property="og:url" content="{url}/"/></head>')
        (root / "robots.txt").write_text(f"User-agent: *\nAllow: /\nDisallow: /jobs.json\nSitemap: {url}/sitemap.xml\n", encoding="utf-8")
        (root / "sitemap.xml").write_text(sitemap(url, entries), encoding="utf-8")
    else:
        (root / "robots.txt").write_text("User-agent: *\nDisallow: /\n", encoding="utf-8")
        (root / "sitemap.xml").unlink(missing_ok=True)
    html.write_text(body, encoding="utf-8")
    print("Public homepage indexing: " + ("enabled" if indexing else "disabled"))


if __name__ == "__main__":
    prepare(ROOT, os.environ.get("PUBLIC_BOARD_URL", ""), os.environ.get("INDEXING_ENABLED") == "true")
