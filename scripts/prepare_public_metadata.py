"""Generate homepage metadata only for the verified production Pages origin.

Indexing is explicitly opt-in. No fabricated JobPosting markup, per-job sitemap
entries, or third-party tracking scripts. No private storage is accessed.
"""
import os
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
    if indexing:
        body = body.replace(marker, '<meta name="robots" content="index,follow"/>')
        body = body.replace("</head>", f'<link rel="canonical" href="{url}/"/>'
                            f'<meta property="og:url" content="{url}/"/></head>')
        (root / "robots.txt").write_text(f"User-agent: *\nAllow: /\nDisallow: /jobs.json\nSitemap: {url}/sitemap.xml\n", encoding="utf-8")
        (root / "sitemap.xml").write_text('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
            f'<url><loc>{url}/</loc></url></urlset>\n', encoding="utf-8")
    else:
        (root / "robots.txt").write_text("User-agent: *\nDisallow: /\n", encoding="utf-8")
        (root / "sitemap.xml").unlink(missing_ok=True)
    html.write_text(body, encoding="utf-8")
    print("Public homepage indexing: " + ("enabled" if indexing else "disabled"))


if __name__ == "__main__":
    prepare(ROOT, os.environ.get("PUBLIC_BOARD_URL", ""), os.environ.get("INDEXING_ENABLED") == "true")
