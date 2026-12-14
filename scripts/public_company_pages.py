"""Deterministic, link-only company pages from the validated public catalog."""
import re
from html import escape
from urllib.parse import urlencode
from xml.etree import ElementTree as ET

from scripts.public_source_review import load_directory


def slug(name):
    value = name.lower().replace("&", " and ").replace("'", "").replace("’", "")
    return re.sub(r"[^a-z0-9]+", "-", value).strip("-")


def company_entries():
    entries = [(slug(e["name"]), e) for e in load_directory()]
    if any(not s for s, _ in entries) or len({s for s, _ in entries}) != len(entries):
        raise ValueError("Invalid or duplicate company page slug")
    return entries


def company_path(key):
    return f"/companies/{key}/"


def page_files():
    return {f"companies/{key}/index.html" for key, _ in company_entries()}


def stylesheet_tags(body):
    # Only reuse Vite's same-origin, hashed CSS assets. No scripts or private data.
    return "".join(f'<link rel="stylesheet" href="{path}"/>'
                   for path in re.findall(r'href="(/assets/[A-Za-z0-9._-]+\.css)"', body))


def render_page(key, entry, entries, origin, indexing, styles):
    name, category, careers = (escape(entry[k], quote=True) for k in ("name", "category", "url"))
    title = f"{name} careers | Job Tracker"
    description = f"Explore the official {name} career website and related employers in {category}."
    canonical = origin + company_path(key)
    metadata = (f'<link rel="canonical" href="{canonical}"/><meta property="og:url" content="{canonical}"/>'
                if indexing else "")
    robots = "index,follow" if indexing else "noindex,nofollow"
    industry = escape("/?" + urlencode({"view": "companies", "industry": entry["category"]}), quote=True)
    related = "".join(f'<li><a href="{company_path(other)}">{escape(e["name"])}</a></li>'
                      for other, e in entries if other != key and e["category"] == entry["category"])
    return f'''<!doctype html>
<html lang="en"><head><meta charset="UTF-8"/><meta name="viewport" content="width=device-width, initial-scale=1"/>
<title>{title}</title><meta name="description" content="{description}"/>
<meta name="robots" content="{robots}"/><meta property="og:type" content="website"/>
<meta property="og:title" content="{title}"/><meta property="og:description" content="{description}"/>
{metadata}<link rel="icon" href="/icon-192.png"/>{styles}</head><body>
<a class="skip" href="#main">Skip to content</a><header><div class="nav"><a class="brand" href="/">Job Tracker</a><nav aria-label="Main navigation"><a href="/?view=companies">All companies</a></nav></div></header>
<main id="main"><section class="hero"><p><a href="/?view=companies">Company careers</a> / <a href="{industry}">{category}</a></p>
<h1>{name} careers</h1><p>Explore the employer's official career website to check current opportunities.</p>
<a class="apply" href="{careers}" target="_blank" rel="noopener noreferrer">Visit official careers</a></section>
<section class="detail"><h2>Find opportunities at {name}</h2><p>Use the employer's website to confirm openings, posting dates, locations and eligibility. Job Tracker is an independent directory, not the employer; this page does not confirm any open vacancies.</p>
<p><a href="/?view=companies&amp;company={key}">Find and bookmark {name} in the directory</a></p></section>
<section class="hero"><h2>More employers in {category}</h2><ul class="company-related">{related}</ul></section>
</main><footer>Apply on official employer sites.</footer></body></html>
'''


def sitemap(origin, entries):
    ns = "http://www.sitemaps.org/schemas/sitemap/0.9"
    ET.register_namespace("", ns)
    root = ET.Element(f"{{{ns}}}urlset")
    for path in ["/", *(company_path(key) for key, _ in entries)]:
        ET.SubElement(ET.SubElement(root, f"{{{ns}}}url"), f"{{{ns}}}loc").text = origin + path
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(root, encoding="unicode") + "\n"


def generate(root, body, origin, indexing):
    entries = company_entries()
    styles = stylesheet_tags(body)
    for key, entry in entries:
        path = root / f"companies/{key}/index.html"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(render_page(key, entry, entries, origin, indexing, styles), encoding="utf-8")
    return entries


def validate_pages(root, files):
    expected = page_files()
    actual = {f for f in files if f.startswith("companies/")}
    if actual != expected:
        raise ValueError("Public company page allowlist mismatch")
    body = (root / "index.html").read_text(encoding="utf-8")
    indexing = "sitemap.xml" in files
    origin = ""
    if indexing:
        match = re.search(r'<link rel="canonical" href="(https://job-tracker-public(?:-[a-z0-9]+)*\.pages\.dev)/"/>', body)
        if not match:
            raise ValueError("Missing public canonical origin")
        origin = match.group(1)
    entries = company_entries()
    styles = stylesheet_tags(body)
    for key, entry in entries:
        if (root / f"companies/{key}/index.html").read_text(encoding="utf-8") != render_page(
                key, entry, entries, origin, indexing, styles):
            raise ValueError("Unexpected public company page content")
    if indexing and (root / "sitemap.xml").read_text(encoding="utf-8") != sitemap(origin, entries):
        raise ValueError("Unexpected public sitemap")
