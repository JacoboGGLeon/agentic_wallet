# Release 1.4.1

Version 1.4.1 requires agentic-systems==2.1.11. Publication identity is recorded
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
ZIP as a separate release asset. Corporate ADA validation follows preparation;
local/personal-Space evidence does not certify corporate permissions or identity.
