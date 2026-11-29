# Chewy software engineer tracker — pilot

Only Chewy is enabled. The official Technology category is crawled for requisition links, and each detail page is read for structured full job descriptions. Software Engineer titles (including senior and numbered levels) are kept; staff, principal, lead and managerial titles are excluded. Positive US location evidence is required. Explicit no-visa-sponsorship wording is excluded; silence is not evidence of sponsorship. Technologies are extracted from the JD. Each requisition ID is unique, even when titles and locations repeat.

## 1. Preview on Windows (no Google account setup needed)
Extract this ZIP into a new folder. Open Command Prompt in the folder containing requirements.txt.

```
py -m pip install -r requirements.txt
py -m tracker.main --preview chewy:chewy
py -m pytest -q
```

Preview prints fetched/matched counts and matching titles. If the site blocks requests, changes markup, requires JavaScript, or lacks complete structured descriptions, the fetch can fail. Do not interpret errors as zero vacancies. Direct HTTP access was not available in the build environment; the adapter was tested with synthetic HTML, not live Python requests.

## 2. Connect Google Sheets
1. Create a blank Google Sheet and copy its ID from the URL between `/d/` and `/edit`.
2. In Google Cloud Console, create a project, enable Google Sheets API, and create a service account. Create a JSON key if allowed by your organization.
3. Share the blank sheet with the service account's client_email as Editor.
4. Create a private GitHub repository and upload the **contents** of this folder, including `.github/workflows/ats.yml`. Never upload the JSON key.
5. In repository Settings > Secrets and variables > Actions, create `SHEET_ID` and `GOOGLE_CREDENTIALS` (the full JSON key contents).
6. In Actions, run **Company boards (ATS + custom pages)** manually. It creates Jobs, Companies and Run log tabs. Scheduled runs are configured every six hours; actual timing depends on GitHub.
7. Run twice, confirm the same requisition IDs are not appended again, and confirm your manual tracking_status and notes remain unchanged.

No Apify account is required. Aggregator automation is disabled. The pilot deliberately does not automatically close missing company jobs until live crawl completeness is validated; check the official link for availability. The underlying project retains other adapters for later expansion. The category crawl may miss jobs classified elsewhere. The first successful live preview and Sheets run are required before calling this deployed or expanding the pilot.

### Pilot v2
Use a fresh Google spreadsheet (new sponsorship column). US-confirmed locations only, including US remote; unknown remote locations are not imported. Explicit no-sponsorship descriptions are excluded; silence is Not specified, not proof of eligibility.
