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
