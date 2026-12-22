# Preparing Wallet 1.5.0

[Product guide](README.md) · [Package and notebook tests](TESTING.md) · [Changes](CHANGELOG.md)

Wallet 1.5.0 targets Agentic Systems 2.2.0 and retains support for 2.1.10 and 2.1.11.
Record the publication identity in the versioned release manifest and CI evidence.
Publish Agentic Systems first, using its reviewed exact-main-commit quality,
mutation and sealed-artifact promotion gates. Wallet CI tests this pair using a
pinned SDK release source commit, then verifies that the published dependency
has the same executable payload.

Require the complete Windows/Linux Python matrix and the Linux notebook,
Streamlit and browser integration job. Publish only the exact artifacts built by
that workflow through the existing Trusted Publisher. Never rebuild or overwrite
an already published version. Keep failed CI attempts and candidate live evidence.

The skill in skills/agentic-wallet retains the original logo. Export its versioned
ZIP as a separate release asset. Verify that the public download matches the
reviewed archive before linking it in public installation instructions.

## Historical checks for 1.4.1

Candidate ADA evidence verified S3 recovery, readback from another kernel and
persistent request budgets. One positive T047 judge returned Markdown-wrapped JSON
and failed strict parsing. Its exact response is retained; do not report that case
as successful semantic acceptance. Read-only inspection left the evidence and
budgets unchanged. Local and personal-Space checks alone do not certify ADA access.

## Post-release ADA documentation · 2026-12-17

The later published-wheel ADA run passed the focused IAM/S3/budget/readback checks.
The [dated record](VALIDATION_ADA_2026-12-17.md) preserves earlier failures and the
source summary-flag correction without changing their original execution results.
Publish updated authoring guidance under `docs-ada-2026-12-17`, with its own skill
ZIP and manifest. Preserve v1.4.1 artifacts and their release manifest. This update
does not publish a new PyPI version; a future version can bundle the newer README.
