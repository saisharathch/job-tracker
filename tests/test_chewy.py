import json
from tracker import chewy, filters, main
from tracker.adapters import Job

def test_title():
    for title in ['Software Engineer I', 'Senior Software Engineer III', 'Software Engineer - Frontend']:
        assert chewy.title_ok(title)
    for title in ['Staff Software Engineer', 'Software Engineer Manager', 'Principal Software Engineer', 'Lead Software Engineer', 'Data Engineer']:
        assert not chewy.title_ok(title)

def test_links():
    assert list(chewy.links('<a href="/us/en/job/R123/Software-Engineer">A</a><a href="/us/en/job/R123">B</a><a href="https://example.com/us/en/job/R999">C</a>')) == ['R123']

def test_fetch_and_filter(monkeypatch):
    posting = {'@type':'JobPosting','title':'Software Engineer II','description':'Build React and Java applications','jobLocation':{'address':{'addressLocality':'Boston','addressRegion':'MA','addressCountry':'US'}}}
    def get(url):
        if 'technology-jobs' in url:
            return '<a href="/us/en/job/R123/Software-Engineer">job</a>'
        return '<script type="application/ld+json">'+json.dumps(posting)+'</script>'
    monkeypatch.setattr(chewy,'checked_get',get)
    jobs=chewy.fetch()
    assert jobs[0].id == 'R123'
    assert len(main.match_all(jobs)[0]) == 1
    jobs[0].description += '. Visa sponsorship is not included.'
    assert not main.match_all(jobs)[0]

def test_confirmed_location():
    assert filters.confirmed_us('Boston, MA')
    assert not filters.confirmed_us('Remote')
    assert not filters.confirmed_us('London, UK')


def test_pilot_sponsorship_and_location():
    for loc in ['Remote - US', 'Remote, United States', 'Dallas, TX', 'Boston, MA']:
        assert filters.confirmed_us(loc)
    for loc in ['Remote', 'Remote - Canada', 'London, UK', '']:
        assert not filters.confirmed_us(loc)
    for jd in ['Immigration sponsorship is not available.', 'Visa sponsorship: No', 'Immigration sponsorship will not be provided.', 'Visa sponsorship is unavailable.']:
        assert filters.sponsorship_status(jd) == 'Not available'
    assert filters.sponsorship_status('Build software using Java.') == 'Not specified'
    assert filters.sponsorship_status('We offer visa sponsorship.') == 'Available (stated)'
