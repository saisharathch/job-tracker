"""Chewy public career pages, using stable requisition IDs and full JSON-LD JDs."""
import re
from urllib.parse import urljoin, urlparse
from html import unescape
from . import custom

URL = 'https://careers.chewy.com/us/en/c/technology-jobs/'
TITLE = re.compile(r'\bsoftware\s+engineer\b', re.I)
EXCLUDE = re.compile(r'\b(?:staff|principal|lead|manager|management|director|head|vp|vice president|chief)\b', re.I)

def title_ok(title):
    return bool(TITLE.search(title) and not EXCLUDE.search(title))

def links(html):
    result = {}
    for raw in re.findall(r'''(?:href|"url"|"jobUrl")\s*[:=]\s*["']([^"']+)["']''', unescape(html), re.I):
        url = urljoin(URL, raw.replace(r'\/', '/'))
        p = urlparse(url)
        m = re.match(r'/us/en/job/(R\d+)(?:/|$)', p.path, re.I)
        if p.scheme == 'https' and p.netloc == 'careers.chewy.com' and m:
            result[m[1].upper()] = 'https://careers.chewy.com/us/en/job/' + m[1].upper()
    return result

def checked_get(url):
    if not custom.allowed(url):
        raise ValueError('robots.txt disallows ' + url)
    return custom._fetch_text(url)

def fetch():
    found = {}
    for offset in range(0, 200, 10):
        html = checked_get(URL if offset == 0 else URL.rstrip('/') + f'?from={offset}&s=1')
        page = links(html)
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
        postings = custom.parse_jsonld(checked_get(url))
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
