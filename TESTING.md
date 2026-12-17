# Testing the candidate

Build/install the wheel, then run pytest. The test extra includes TLS fixtures.
CI covers Linux/Windows with Python 3.11, 3.12, 3.14, plus notebook/dashboard/browser
integration on Linux. AWS and inference in CI are synthetic; they do not certify
real ADA policies or model access. Tests execute the installed wheel, not library sources.

```bash
python -m pip install build
python -m build --outdir release-dist
python -m pip install 'release-dist/agentic_wallet-1.4.1-py3-none-any.whl[monitor,test]'
python -m playwright install chromium
python -m pytest
```
