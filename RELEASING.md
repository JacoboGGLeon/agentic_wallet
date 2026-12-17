# Release 1.4.1

Version 1.4.1 supports Agentic Systems 2.1.10 and 2.1.11; release validation pairs
it with 2.1.11. Publication identity is recorded
in the versioned GitHub release manifest and CI evidence.
Publish Agentic Systems first, using its reviewed exact-main-commit quality,
mutation and sealed-artifact promotion gates. Wallet CI tests this pair using a
pinned SDK release source commit, then verifies that the published dependency
has the same executable payload.

Require the complete Windows/Linux Python matrix and the Linux notebook,
Streamlit and browser integration job. Publish only the exact artifacts built by
that workflow through the existing Trusted Publisher. Never rebuild or overwrite
an already published version. Keep failed CI attempts and candidate live evidence.

The skill in skills/agentic-wallet retains the original logo. Export its versioned
ZIP as a separate release asset. The GitHub and PyPI descriptions include direct
versioned skill download links and executable public-API examples.

Candidate ADA evidence verified S3 recovery, readback from another kernel and
persistent request budgets. One positive T047 judge returned Markdown-wrapped JSON
and failed strict parsing. Its exact response is retained; do not report that case
as successful semantic acceptance. Read-only inspection left the evidence and
budgets unchanged. Local and personal-Space checks alone do not certify ADA access.
