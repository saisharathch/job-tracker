"""Chewy public career pages, using stable requisition IDs and full JSON-LD JDs."""
import re
import json
from urllib.parse import urljoin, urlparse
from html import unescape
from . import custom

URL = 'https://careers.chewy.com/us/en/c/technology-jobs'
TITLE = re.compile(r'\bsoftware\s+engineer\b', re.I)
EXCLUDE = re.compile(r'\b(?:distinguished|fellow|staff|principal|lead|manager|management|director|head|vp|vice president|chief)\b', re.I)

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

def search_counts(html):
    """Read the public embedded Phenom search response, not unrelated counters."""
    match = re.search(r'"eagerLoadRefineSearch"\s*:\s*', html)
    if match:
        try:
            data, _ = json.JSONDecoder().raw_decode(html[match.end():])
            hits, total = data.get('hits'), data.get('totalHits')
            if data.get('status') == 200 and type(hits) is int and type(total) is int and 0 <= hits <= total:
                return hits, total
        except (ValueError, TypeError, AttributeError):
            pass
    return None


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
            initial = page.content()
            counts = search_counts(initial) if '/job/' not in url else None
            if counts and counts[0] == 0:
                return initial
            try:
                page.locator(selector).first.wait_for(state='attached', timeout=30000)
            except BrowserTimeout:
                html = page.content()
                if ('/job/' not in url and (links(html) or (search_counts(html) is not None and search_counts(html)[0] == 0))) or ('/job/' in url and custom.parse_jsonld(html)):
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
    total = None
    partial = False
    for offset in range(0, 200, 10):
        list_url = URL if offset == 0 else URL.rstrip('/') + f'?from={offset}&s=1'
        try:
            html = browser_get(list_url) if browser_mode else checked_get(list_url)
        except Exception as exc:
            if not found: raise
            print(f'Chewy pagination deferred at offset {offset}: {type(exc).__name__}', flush=True)
            partial = True
            break
        page = links(html)
        if not page and offset == 0:
            browser_mode = True
            html = browser_get(list_url)
            page = links(html)
        counts = search_counts(html)
        if counts is not None:
            hits, total = counts
            if hits == 0:
                if offset >= total and len(found) >= total:
                    break
                if not found:
                    raise ValueError(f'Chewy returned an empty page before all {total} jobs were collected')
                partial = True
                break
        fresh = set(page) - set(found)
        if not fresh:
            if total is not None and len(found) < total:
                partial = True
                print(f'Chewy pagination repeated: retaining {len(found)} of {total} listing links', flush=True)
            break
        found.update(page)
        if total is not None and len(found) >= total:
            break
        if total is None and len(page) < 10:
            break
    else:
        partial = True
        print('Chewy pagination safety limit reached; retaining partial results', flush=True)
    if total is not None and len(found) < total:
        partial = True
        print(f'Chewy partial collection: {len(found)} of {total} jobs; no closure inferred', flush=True)
    if total == 0 and not found:
        return []
    if not found:
        raise ValueError('No Chewy requisition links found; site may require JavaScript')
    jobs = []
    deferred = []
    for jid, url in found.items():
        try:
            postings = custom.parse_jsonld(browser_get(url) if browser_mode else checked_get(url))
            if not postings and not browser_mode:
                postings = custom.parse_jsonld(browser_get(url))
            if len(postings) != 1:
                deferred.append(jid)
                continue
            job = custom.to_job(postings[0], url, 'Chewy')
            if job is None:
                continue
            if not job.description:
                deferred.append(jid)
                continue
            job.id, job.token, job.url = jid, 'chewy', url
            jobs.append(job)
        except Exception as exc:
            deferred.append(jid)
            print(f'Chewy detail deferred: {jid}: {type(exc).__name__}', flush=True)
    if deferred:
        print(f'Chewy partial details: {len(jobs)} parsed, {len(deferred)} deferred; IDs: {", ".join(deferred)}', flush=True)
    if (deferred or partial) and not jobs:
        raise ValueError('Chewy: all available details failed or were incomplete')
    return jobs
