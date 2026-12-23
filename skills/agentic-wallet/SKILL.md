---
name: agentic-wallet
description: Configure and validate Agentic Wallet capture, history, S3 or local persistence and inference budgets for Agentic Systems using Bedrock IAM/API key, OpenAI, Ollama or vLLM in SageMaker Studio or local environments.
metadata:
  short-description: Capture and inspect Agentic Systems executions
---

# Agentic Wallet

![Agentic Wallet](assets/agentic-wallet.png)

Use the public `agentic_wallet` module and one Wallet handle. Distribution name:
`agentic-wallet`. This skill targets Wallet 1.5.0 with Agentic Systems 2.2.0 (also compatible with 2.1.10 and 2.1.11),
Python 3.11+. Verify installed versions and signatures before executing examples;
check current PyPI metadata when asked for the latest version. Do not confuse
the original bundle folder version 1.4.2 with the Python package version.
Wallet 1.3.0 lacks path= and protect().

This is a Codex/ChatGPT instruction skill, separate from a runtime
`agentic_systems.skill`. It does not install the library or change credentials.

## Check the active Python first

Importing this Skill does not install the Python packages. Before writing or
running version-specific code, check the user's actual interpreter or notebook
kernel once. Run this read-only snippet there when available. If you only have
a separate sandbox, ask for the output from the target instead. Do not infer
the user's versions from your sandbox. Skip setup for conceptual questions.

```python
import sys
from importlib.metadata import PackageNotFoundError, version

print(sys.executable, sys.version.split()[0])
if not ((3, 11) <= sys.version_info[:2] <= (3, 14)):
    print("Use a tested Python 3.11 through 3.14 environment.")
for package, target in {'agentic-systems': '2.2.0', 'agentic-wallet': '1.5.0'}.items():
    try:
        installed = version(package)
    except PackageNotFoundError:
        installed = "missing"
    status = "OK" if installed == target else "check compatibility"
    print(f"{package}: {installed} (guide {target}) - {status}")
```

Report missing packages or mismatches before suggesting examples. If the
versions match, continue without reinstalling. Systems 2.1.10 and 2.1.11 also work with Wallet 1.5.0. Keep those installations for supported routes. Direct Tool capture with context needs Systems 2.2.0.
Respect project pins. Never silently replace or downgrade dependencies.

If setup is needed, explain the difference and offer this command in a fresh
environment only after verifying the versions exist on the chosen index:

```bash
python -m pip install "agentic-systems==2.2.0" "agentic-wallet==1.5.0"
```

Use the printed interpreter in place of `python`. In a notebook use `%pip install`
with the same pins, then restart the kernel and repeat the check. Before
publication use matching verified local wheels or explain what is unavailable.
Do not install without permission. Check signatures after installation.

## Pair with the Systems skill

Use a clean project and the two matching wheels. Install the Systems authoring
skill with `agentic-systems skill install` and extract this skill alongside it
under `.agents/skills/agentic-wallet`. Avoid overwriting an existing directory.
Check the environment with `agentic-systems doctor`. Use `agentic-wallet doctor`
after selecting a destination. It reads identity and storage configuration,
which may involve AWS for S3. Neither default command performs inference.

For a first check use an empty local directory, with no S3 configuration.
Run the following Python blocks in separate processes from the same directory.

```python
import agentic_systems as toolkit
import agentic_wallet as walletkit

@toolkit.tool
def double(value: int) -> dict:
    """Double a counter."""
    return {"value": 2 * value}

actor = toolkit.Agent("counter", runtime=toolkit.runtime(provider="python-runtime"),
                      skills=(toolkit.skill(name="math", tools=(double,)),))
with walletkit.capture(path="./skill-check") as wallet:
    result = actor.run({"value": 3})
    assert result.ok and result.data["value"] == 6
    assert wallet.execution(result.execution_id).evidence() == result.evidence()
```

```python
import agentic_wallet as walletkit

reader = walletkit.open(path="./skill-check")
history = reader.history()
assert history.total == 1
assert reader.execution(history[0].id).evidence()["data"]["value"] == 6
```

## Configure and capture

Install into the intended kernel or isolated environment:

```python
%pip install "/path/to/agentic_systems-2.2.0-py3-none-any.whl" "/path/to/agentic_wallet-1.5.0-py3-none-any.whl[monitor]"
```

Restart an existing kernel after upgrading. Omit optional extras when unnecessary.
Use the user's authorized S3 destination; do not invent a bucket or silently
reuse a production prefix. Pass `s3=` to the handle for task-local configuration;
use `configure(s3=..., timezone=...)` when persistent configuration is wanted.
For local files without AWS, use path= instead of s3=. These are mutually
exclusive. session= on activate/open/capture configures S3, not inference.

```python
import agentic_wallet as walletkit

wallet = walletkit.activate(s3=S3_URI)
try:
    result = system.run(input_data)
    assert result.ok
    history = wallet.history()
    usage = wallet.usage()
finally:
    wallet.deactivate()
```

With Systems 2.2.0, direct Tool.run and Tool.arun also create roots. Nested Tools stay in the parent evidence. Use `with walletkit.Wallet(path="./research"):` for a temporary scope.

`activate` enables process capture for Agent/System/Environment/Eval sync and
async runs, compiled run/arun and compiled resume/aresume. `capture(...)` bounds capture to a context manager. `open(...)` is read-only
and does not activate capture. Run the graph through its owning Agent, System or
Environment. Check result errors, invariants and persisted evidence; successful
computation alone does not establish successful recording.

S3 uses a consistent AWS storage principal and, in Studio, its metadata.
Historical ADA employees keep their prior paths. Personal Studio owners need
no employee pattern. Shared Spaces without an attributable person use an
explicitly labeled role/principal namespace; do not describe that as personal
isolation. Outside Studio, S3 uses a stable AWS principal. Local files use an
OS-user/machine namespace and filesystem permissions, without calling AWS.
Identity labels do not replace IAM/ACL authorization. Metadata that is present
but invalid fails rather than silently changing scope. Treat IdentityError or
ScopeChangedError as blockers; do not fabricate a person. Credentials and boto3
sessions stay outside business state, Context and exported evidence.

## Query evidence

Use `wallet.history()`, `wallet.execution(id)`, `wallet.usage()` and
`wallet.status()`. Inspect `execution.evidence()` for the actual work. History
and usage count roots without counting nested participants twice. Reports are
snapshots: export with `to_dict()`/`to_json()` or display with `show()`.
Use a separate process/kernel to verify persisted readback. A fresh read-only
handle should neither activate capture nor write new execution records.

`wallet.monitor()` requires the monitor extra. Start it only when requested or
needed for UI validation; verify its returned proxy URL in the intended Studio
environment, then stop test monitors. Simulated proxy tests do not certify live
Studio browser access. Consult [API notes](references/api-notes.md) for budgets
and error boundaries.

## Recover lineage

Use `reader = walletkit.open(path="./my-wallet")` for an existing local
destination. Inspect `reader.execution(execution_id).result().lineage().to_dict()`
to follow Tool calls across Environment steps. For incomplete or incompatible
results, inspect the saved evidence directly. Never rerun a model for readback.

## Validate and deliver

Start with deterministic Agent/System/Environment graphs, sync/async capture,
nested lineage, unique roots, usage, serialization and negative controls.
Simulate AWS and model responses for offline tests and label them explicitly.
For real AWS, verify STS, Studio identity and the authorized S3 prefix before
writing. Preserve failures and distinguish installation, simulated integration,
live S3 and live inference in the report.

Real inference requires a specified model, region/endpoint and an authorized
request or money cap. Create a persistent budget from wallet.budget and wrap
model work in budget.protect(provider=..., endpoint=...). The guard supports
openai-runtime, ollama-runtime, vllm-runtime and bedrock-runtime (IAM or API key), across SDK
worker threads in the current process. Declare custom endpoints exactly as on
the runtime. Keep the context open until workers/streams finish; caller timeouts
do not necessarily kill workers. SDK retries and failures consume reservations.
The 1.3 session= binding remains compatible; bind it before constructing clients.
Do not silently switch models or use a simulated success as
proof of real inference. Keep wheel hashes, dependency versions, test results
and runnable source with the delivery. The wheel does not materialize notebooks
or this skill. Permission to test does not imply publishing or deploying.

Sources: [Wallet PyPI](https://pypi.org/project/agentic-wallet/),
[Wallet repository](https://github.com/JacoboGGLeon/agentic_wallet),
[Systems PyPI](https://pypi.org/project/agentic-systems/).

Use the same vLLM endpoint for the runtime and budget guard. The default is
`http://127.0.0.1:8000/v1`. Supported HTTPX and botocore requests are counted.
Direct HTTP probes such as Doctor fall outside the guard. Read remaining
attempts with `budget.remaining()` or `budget.status().remaining`. Preserve
the budget name, limit and destination across restarts.

For an auditable sequence, model independent Tools as explicit Systems Graph nodes. A Skill groups capabilities and instructions without scheduling them. An Agent can own the graph and a System can coordinate participants. Inspect the recorded root and descendants. Never infer extra nodes from nested Python calls or present a later audit as part of the original sale.

## London bakery walkthrough

[Run the London bakery notebook](https://github.com/JacoboGGLeon/agentic_wallet/blob/main/examples/Two_Wallets.ipynb). Read the `personal` and `business` directories produced by the Systems Saturday example under the original identity. Use the `receipt-id.json` file in each folder and the additional `cost-id.json` in `business`. The notebook can also create standalone fixtures. Project fields before capture, verify both histories before and after readback, and obtain fresh approval for any new order. Filesystem or IAM permissions must enforce access.

Six regular pastries and a loaf exceed 300 MXN. Three vanilla minis, three chocolate minis and one traditional loaf cost GBP 10.50 or 264.60 MXN at the example rate including the fee. A new rate of 25 gives 275.63 MXN. Treat the two live model examples as historical measurements. Reopening a receipt requires no inference.

## Published ADA validation · 2026-12-17

The published Systems 2.1.11 / Wallet 1.4.1 pair passed focused Bedrock IAM, S3
capture, strict positive/negative judges, persistent parent/subbudget accounting
and fresh-kernel readback in enterprise ADA. The user-run report verified 22 new
roots and 26 historical anchors; readback used zero inference or S3 writes.

Read [the validation guidance](references/ada-validation.md) before asserting scope,
repeating judge tests or diagnosing readback. Preserve every failed attempt and use
the latest outcome per check for the current summary; a failed live case still
blocks acceptance. Allow two Tool turns, compare full Eval snapshots and validate
Bedrock ToolEnvelope data explicitly. A new kernel requires nonce and PID checks.

This closes the focused published-wheel validation. The full API/framework/model
matrix, full Tool/judge retest with the refreshed Bedrock API key and live enterprise
monitor browser/proxy access remain outside its scope. The historical skill
revision `ada-20261217` belongs to Wallet 1.4.1.
