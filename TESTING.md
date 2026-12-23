# Testing Agentic Wallet 1.5.0

[Installation](README.md#installation) · [API](API.md) · [Release procedure](RELEASING.md)

The root README supplies the package description. Keep the library copy identical. CI compares both, checks wheel and sdist metadata and runs the offline example in separate processes.

Build/install the wheel, then run pytest. The test extra includes TLS fixtures.
CI covers Linux/Windows with Python 3.11, 3.12, 3.13, 3.14, plus notebook/dashboard/browser
integration on Linux. AWS and inference in CI are synthetic; they do not certify
real ADA policies or model access. Tests execute the installed wheel, not library sources.

```bash
python -m pip install build
python -m build --outdir release-dist
python -m pip install ./agentic_systems-2.2.0-py3-none-any.whl 'release-dist/agentic_wallet-1.5.0-py3-none-any.whl[monitor,test]'
python -m playwright install chromium
python -m pytest
```

## Mutation testing

Run `python scripts/check_mutations.py` from the checkout in a clean environment with the SDK pinned by quality, Wallet and pytest installed. Use a fresh workspace for each run. The runner refuses to replace an existing `mutation-results/` directory.

The mutation-quality workflow exercises 25 targeted changes to request accounting, scope, activation, direct and nested capture, reconstruction, local storage and simulated S3. Each case edits one expression or statement in a disposable copy of Wallet. A subprocess imports that copy, checks its path and runs the named regression test. The same selectors must first pass on an unchanged copy. A survivor, stale edit, timeout, skipped test, collection error or setup failure fails the job. Reported kills apply to this catalog only. This is a focused fault-injection suite, separate from the Systems mutmut campaign.

Download `wallet-mutation-results` for the commit IDs, source hashes, failures, pytest logs and JUnit XML. Keep the catalog and its tests together when changing implementation details.
