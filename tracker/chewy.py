"""Chewy public career pages, using stable requisition IDs and full JSON-LD JDs."""
import re
from urllib.parse import urljoin, urlparse
from html import unescape
from . import custom

URL = 'https://careers.chewy.com/us/en/c/technology-jobs'
TITLE = re.compile(r'\bsoftware\s+engineer\b', re.I)
EXCLUDE = re.compile(r'\b(?:staff|principal|lead|manager|management|director|head|vp|vice president|chief)\b', re.I)

def title_ok(title):
    return bool(TITLE.search(title) and not EXCLUDE.search(title))

def links(html):
    result = {}
    for raw in re.findall(r'''(?:href|"url"|"jobUrl")\s*[:=]\s*["']([^"']+)["']''', unescape(html), re.I):
        url = urljoin(URL + '/', raw.replace(r'\/', '/'))
        p = urlparse(url)
        m = re.match(r'/us/en/job/([A-Za-z0-9_-]+)(?:/|$)', p.path, re.I)
        if p.scheme == 'https' and p.netloc == 'careers.chewy.com' and m:
            result.setdefault(m[1].upper(), url.split('?')[0].split('#')[0])
    return result

def checked_get(url):
    if not custom.allowed(url):
        raise ValueError('robots.txt disallows ' + url)
    return custom._fetch_text(url)

def browser_get(url):
    if not custom.allowed(url):
        raise ValueError('robots.txt disallows ' + url)
    from playwright.sync_api import sync_playwright, TimeoutError as BrowserTimeout
    with sync_playwright() as pw:
        import os
        browser = pw.chromium.launch(headless=os.getenv('CHEWY_HEADFUL') != '1')
        try:
            page = browser.new_page()
            response = page.goto(url, wait_until='domcontentloaded', timeout=60000)
            if response and response.status >= 400:
                raise ValueError(f'Chewy returned HTTP {response.status}')
            selector = 'a[href*="/us/en/job/"]' if '/job/' not in url else 'script[type="application/ld+json"]'
            try:
                page.locator(selector).first.wait_for(state='attached', timeout=30000)
            except BrowserTimeout:
                html = page.content()
                if ('/job/' not in url and links(html)) or ('/job/' in url and custom.parse_jsonld(html)):
                    return html
                from pathlib import Path
                debug = Path('chewy-debug')
                debug.mkdir(exist_ok=True)
                (debug / 'page.html').write_text(html, encoding='utf-8')
                page.screenshot(path=str(debug / 'page.png'))
                print(f'Chewy diagnostic: URL={page.url}, title={page.title()!r}, HTTP={response.status if response else "unknown"}')
                print('Screenshot saved to chewy-debug/page.png')
                raise ValueError('No expected job data after browser load. Inspect chewy-debug/page.png.') from None
            return page.content()
        finally:
            browser.close()


def fetch():
    found = {}
    browser_mode = False
    for offset in range(0, 200, 10):
        list_url = URL if offset == 0 else URL.rstrip('/') + f'?from={offset}&s=1'
        html = browser_get(list_url) if browser_mode else checked_get(list_url)
        page = links(html)
        if not page and offset == 0:
            browser_mode = True
            page = links(browser_get(list_url))
        fresh = set(page) - set(found)
        if not fresh:
            break
        found.update(page)
        if len(page) < 10:
            break
    else:
        raise ValueError('pagination safety limit reached')
    if not found:
        raise ValueError('No Chewy requisition links found; site may require JavaScript')
    jobs = []
    for jid, url in found.items():
        postings = custom.parse_jsonld(browser_get(url) if browser_mode else checked_get(url))
        if not postings and not browser_mode:
            postings = custom.parse_jsonld(browser_get(url))
        if not postings:
            raise ValueError('No full JobPosting data for ' + jid)
        if len(postings) != 1:
            raise ValueError('Unexpected number of JobPosting records for ' + jid)
        job = custom.to_job(postings[0], url, 'Chewy')
        if job is None:
            continue
        if not job.description:
            raise ValueError('Missing description for ' + jid)
        job.id, job.token, job.url = jid, 'chewy', url
        jobs.append(job)
    return jobs
