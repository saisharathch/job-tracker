# Phase 101: Public visa sponsorship evidence

Public job filters distinguish employer-stated availability, employer-stated unavailability,
and unconfirmed or not specified. "Any" includes all three. Legacy saved searches with the
positive-only checkbox are migrated to the equivalent explicit status. All public job cards
show an evidence label, including missing information. Job details ask users to confirm role
and visa eligibility with the employer. These are statements in source data, not a guarantee
that a particular applicant qualifies.

The private collector now treats additional conditional positive statements (including
immediately following sponsorship-specific qualifications) as unknown. The existing explicit
negative exclusion takes precedence. Existing historical rows may retain earlier evidence
until their next successful collection. No new raw job description, applicant data, or
permission field is published; the existing public snapshot schema and gates are unchanged.

After merging, verify the public job listing filters with a test snapshot in CI. Real listings
remain unavailable until approved employers satisfy the publication gates. The public directory
remains accessible to anonymous users; no additional service or paid hosting is required.
