# Phase 75 — Public listing generation quality

Public publishing remains opt-in. The private tracker is unchanged.

Approved direct ATS listings now require all of the following:
- The company is enabled in the current Companies registry and the adapter and exact native listing-prefix board token match.
- Phase 85 requires a structured, recorded redistribution review whose review date and deadline encompass the current UTC day. Review deadlines are no more than one year after review. Unknown, future or expired evidence is withheld on the next export; no approval is inferred from a public ATS or career link.
- Discovery Audit reports a complete direct collection within the last eight hours, with no error.
- The row was observed in the exact UTC minute recorded by that collection; the native board and requisition ID must match its listing URL.
- Existing requirements still apply: Active, zero missed runs, employer posting date under 30 days, approved source and URL, recent observation, and no recent repeated 404/410 hold. A held exact URL cannot be published using a different stored key.

An ambiguous, failed, partial or unsupported employer is withheld from the public export; other eligible employers may still publish. Indexed search, cached results, Workday/custom employer sites (including Walmart) are not included in this initial public generation check. Their private collection and official careers links are unaffected. The currently empty public employer approval list is not changed.

Check the **Public listing quality** section of the existing publish workflow summary for aggregate counts. There are no extra external job requests, paid APIs, or new credentials. If Discovery Audit or Companies evidence is unavailable or structurally invalid, publishing fails closed; if evidence is present but no employer qualifies, a new empty catalog is published rather than preserving outdated listings. The public directory remains available.

For source onboarding, run **Public employer source review** for a read-only
candidate inventory and the optional bounded career-link check. See
[public launch checklist](PUBLIC_LAUNCH_CHECKLIST.md) for the structured review
schema. The workflow never enables a source or determines legal permission.
