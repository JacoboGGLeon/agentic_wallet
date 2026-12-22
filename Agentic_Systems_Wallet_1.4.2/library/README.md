# Agentic Wallet

<p align="center">
  <img src="https://raw.githubusercontent.com/JacoboGGLeon/agentic_wallet/main/Agentic_Systems_Wallet_1.4.2/library/agentic_wallet/assets/agentic-systems-wallet.png" alt="Agentic Wallet" width="360">
</p>

<p align="center">
  <a href="https://pypi.org/project/agentic-wallet/"><img src="https://img.shields.io/pypi/v/agentic-wallet" alt="Latest version on PyPI"></a>
  <a href="https://github.com/JacoboGGLeon/agentic_wallet/blob/main/API.md"><img src="https://img.shields.io/badge/Python-3.11%20%E2%80%93%203.14-blue" alt="Python 3.11 through 3.14"></a>
  <a href="https://github.com/JacoboGGLeon/agentic_wallet/actions/workflows/ci.yml"><img src="https://github.com/JacoboGGLeon/agentic_wallet/actions/workflows/ci.yml/badge.svg?branch=main" alt="Quality on main"></a>
</p>

**Keep an execution record after Python exits and put a persistent limit on model requests.** Agentic Wallet captures runs from [Agentic Systems](https://github.com/JacoboGGLeon/agentic_systems) in a local directory or Amazon S3. Look up a run by ID, inspect its nested evidence and account for retries across sessions.

**Would you pay this $2,500 invoice?** You ordered 100 units at $25 each. The supplier billed all 100. Your warehouse counted 92. Tomorrow, a reviewer will ask why you flagged $200. Recover the original calculation even after the notebook restarts.

[Install](#installation) · [Build the example](#from-zero-to-hero) · [Storage](#two-storage-patterns) · [Tutorials](#tutorials) · [API](https://github.com/JacoboGGLeon/agentic_wallet/blob/main/API.md) · [CLI](https://github.com/JacoboGGLeon/agentic_wallet/blob/main/API.md#cli)

## Installation

This guide covers **Wallet 1.5.0 with Systems 2.2.0**. Use a clean Python 3.11–3.14 environment. The adapter also supports Systems 2.1.10 and 2.1.11. Wallet 1.4.1 users should keep their older SDK until they can upgrade both packages together.

When your [index](https://pypi.org/project/agentic-wallet/) lists both versions, install the Python API with the first command or include the dashboard with the second.

```bash
python -m pip install "agentic-systems==2.2.0" "agentic-wallet==1.5.0"
python -m pip install "agentic-systems==2.2.0" "agentic-wallet[monitor]==1.5.0"
```

With verified local files, run the following from their directory. Omit `[monitor]` for the API alone.

```bash
python -m pip install ./agentic_systems-2.2.0-py3-none-any.whl "./agentic_wallet-1.5.0-py3-none-any.whl[monitor]"
```

From a Wallet checkout, install the matching SDK first, then run `python -m pip install .` at the repository root. In Jupyter, use `%pip` in the active kernel and restart after upgrading.

```bash
python -m pip check
agentic-systems version
agentic-systems doctor --text
```

## Activate once

For an existing Systems application, start capture before the first run.

```python
import agentic_wallet as walletkit

wallet = walletkit.activate(path="./my-wallet")
```

With a configured destination, use `walletkit.activate()` instead. An explicit path or S3 URI takes priority. Otherwise Wallet checks S3 (environment then configuration), then local storage in the same order, then the legacy S3 setting. A missing destination or an invalid selected destination stops activation. Keep running your Agents, Systems, Environments and Evals as usual. With Systems 2.2.0, direct Tool.run and Tool.arun calls are captured too. Tools inside an Agent or Eval stay in the parent evidence. Use `wallet.history().show()` to inspect records and `wallet.deactivate()` to stop admitting new runs. Existing runs keep their recorder.

One process has one global destination. For a different destination inside a block, use `with walletkit.capture(path="./research") as research:`. The previous destination resumes on exit. Use `walletkit.open(...)` to read without activating capture.

To reuse destinations, construct handles without activating them. For example, `research = walletkit.Wallet(path="./research")` and `personal = walletkit.Wallet(path="./personal")` can coexist. Use `with research:` for a block or `personal.activate()` for the process. Stop any other global capture first.

## Why Agentic Wallet

A printed answer disappears with the kernel. A saved execution lets you trace the answer back to the inputs, Tool calls, nested participants and errors. A request budget answers a separate question. How many more attempts can a worker make under the same limit?

```mermaid
flowchart LR
    accTitle: Wallet captures runs locally or on S3 and reopens the evidence by ID
    R[Run] --> W[Wallet]
    W --> L[Local]
    W --> S[S3]
    L --> I[Execution ID]
    S --> I
    I --> E[Lineage]
```

## Two storage patterns

| Question | Local directory | S3 prefix |
| --- | --- | --- |
| What do I supply? | An explicit path on a filesystem with locking and atomic rename. | An authorized prefix and a storage identity with the required access. |
| What identifies the records? | The storage location and local identity, including the machine. | The resolved identity and applicable Studio scope within the prefix. |
| How do I read them again? | Open the same absolute path under the same identity. | Reconnect to the same scope with a valid session. |
| Where should I start? | Offline development and tests. | Authorized AWS workloads and cross-kernel inspection. |

Choose one of `path=` and `s3=`. A boto3 session resolves AWS credentials and region. Wallet uses `session=` for S3 storage. Systems uses a Bedrock runtime session for inference with IAM. Passing a session to `wallet.budget(...)` attaches protection to Bedrock clients created afterwards with that session. These roles can use separate credentials. Deactivating capture leaves the budget binding intact. A provider API key does not grant access to the bucket. Different principals can see different histories under one prefix.

## What you can build

| Goal | Start with | Inspect |
| --- | --- | --- |
| Record a short workflow | `capture(...)` | Both successful and failed runs |
| Reopen a notebook result | `open(...)` | Evidence for an execution ID |
| Review a series of runs | `history()` and `usage()` | Root executions and aggregated consumption |
| Limit model requests | `budget(...)` and `protect(...)` | Used and remaining attempts |
| Explore results visually | Optional monitor | History, usage and individual executions |

## From zero to hero

Use a fresh directory and the paired wheels. Save Levels 1 through 3 as `audit.py`. This is the [Systems investigation](https://github.com/JacoboGGLeon/agentic_systems#from-zero-to-hero) with just the quantity checks. No model or cloud account is needed.

### Level 1 — Save the first $200 finding

```python
import agentic_systems as toolkit
import agentic_wallet as walletkit

@toolkit.tool
def reconcile(invoiced: int, received: int, unit_usd: int) -> dict:
    """Flag billed units missing from the delivery."""
    if min(invoiced, received, unit_usd) < 0:
        raise ValueError("Quantities and price must be nonnegative")
    missing = max(invoiced - received, 0)
    return {"missing": missing, "disputed_usd": missing * unit_usd}

invoice = {"invoiced": 100, "received": 92, "unit_usd": 25}

with walletkit.capture(path="./my-wallet") as wallet:
    result = reconcile.run(invoice)
    assert result.ok and result.data == {"missing": 8, "disputed_usd": 200}
    assert wallet.execution(result.execution_id).evidence() == result.evidence()
```

### Level 2 — Stop the batch at $250 in disputes

```python
from pydantic import BaseModel

class Invoice(BaseModel):
    invoiced: int
    received: int
    unit_usd: int
    missing: int = 0
    disputed_usd: int = 0
    action: str = "pending"

steps = toolkit.Graph(Invoice)
steps.add_node("compare", reconcile)
steps.add_edge(toolkit.START, "compare")
steps.add_edge("compare", toolkit.END)
audit = toolkit.System("invoice_review", graph=steps)

batch = toolkit.Graph(Invoice)
batch.add_node("audit", audit)
batch.add_edge(toolkit.START, "audit")
batch.add_edge("audit", toolkit.END)

def update(state, record, result):
    return {"usd": state["usd"] + result.data["disputed_usd"]}

def stop(state, result):
    return state["usd"] >= 250

queue = toolkit.Environment(
    "queue", graph=batch,
    records=(invoice, dict(invoice, received=98), dict(invoice, received=90)),
    state={"usd": 0}, update=update, stop=stop, max_steps=3,
)
```

```mermaid
flowchart LR
    accTitle: Two invoices reach the review limit and leave a trace for the reviewer
    A["Environment"] --> B["Invoice 1 · USD 200"]
    A --> C["Invoice 2 · USD 50"]
    B --> D["Stop at USD 250"]
    C --> D
    D --> E["Inspect lineage"]
```

### Level 3 — The supplier promised replacements. Can you prove what happened?

> Eight units were damaged in transit. We will ship replacements on Friday.

The note promises dispatch on Friday. A reviewer still needs the original counts. Capture the batch and a separate invalid submission, then keep their IDs for the next shift.

```python
from pathlib import Path

wallet = walletkit.activate(path="./my-wallet")
try:
    batch_result = queue.run()
    rejected = audit.run(dict(invoice, received=-1))
    assert batch_result.ok and batch_result.data["summary"]["state"]["usd"] == 250
    assert not rejected.ok
    assert wallet.execution(rejected.execution_id).evidence() == rejected.evidence()
finally:
    wallet.deactivate()

Path("invoice-ids.txt").write_text(
    batch_result.execution_id + "\n" + rejected.execution_id, encoding="utf-8"
)
```

Run `python audit.py`. The standalone Tool, the Environment and the rejected System create three root records. The two checks inside the batch stay in its evidence.

### Level 4 — Reconstruct the dispute after a restart

Run `python review.py` in the same directory under the same identity with the following code. The reader needs only Wallet, the paired SDK and the saved records. No business functions run again.

```python
from pathlib import Path
import agentic_wallet as walletkit

ids = Path("invoice-ids.txt").read_text(encoding="utf-8").splitlines()
reader = walletkit.open(path="./my-wallet")
execution = reader.execution(ids[0])
round_result = execution.result()
assert round_result.evidence() == execution.evidence()
assert reader.execution(ids[1]).evidence()["errors"]

trace = round_result.lineage(question="Why did the queue stop?").to_dict()
assert trace["execution_id"] == round_result.execution_id
checks = [step for step in trace["steps"]
          if step["kind"] == "tool" and step["title"] == "reconcile"]
amounts = [step["evidence"]["output"]["data"]["disputed_usd"] for step in checks]
assert amounts == [200, 50]
print(amounts)
```

### Level 5 — Inspect history and usage

Append this block to `review.py`.

```python
latest = reader.latest()
assert latest is not None
history = reader.history()
assert history.total >= 3
history.show()
reader.usage().show()
```

Use `reader.latest(name=..., status=...)` for the newest matching root by start time. Empty queries return `None`. An execution can be incomplete. If its evidence cannot round-trip through the installed SDK, `execution.result()` raises `walletkit.CaptureError`. Inspect `execution.evidence()` for the saved snapshot.

History counts unique root executions. Select an execution to inspect nested participants without counting their usage a second time. Capture supports Agent, System, Environment and Eval runs, including compiled executions.

### Level 6 — Check a persistent request budget

Append this block to `audit.py` and run the file again. The three local executions add three more records. Checking capacity consumes no requests.

```python
with walletkit.capture(path="./my-wallet") as wallet:
    budget = wallet.budget(name="invoice-demo-v1", limit=4)
    before = budget.used()
    budget.check_available()
    assert budget.remaining() == 4 - before
    assert budget.used() == before
    budget.status().show()
```

A budget name identifies a persistent counter in its scope. Reopening that budget preserves previous usage. A check only observes capacity. Each matching request under protection reserves a slot before sending, including attempts that fail or retry.

```mermaid
flowchart LR
    accTitle: Retries consume request slots and reading evidence consumes none
    A["Start 0/4"] --> B["Failure 1/4"]
    B --> C["Retry succeeds 2/4"]
    C --> D["Read evidence 2/4"]
```

The diagram illustrates accounting. The offline example sends zero requests. A request cap does not bound tokens, cost or latency.

## Runtime and providers

The following helper defines a guarded operation. Calling it with a model-backed actor can spend real requests. Configure the actor separately, agree on the budget first and keep protection active until the workers finish.

```python
def run_with_limit(wallet, actor, prompt):
    limit = wallet.budget(name="invoice-demo-v1", limit=4)
    with limit:
        return actor.run(prompt)
```

The context covers the four default routes below across the **whole process**, including worker threads. It rejects unmatched HTTPX POSTs, including unrelated uploads, and unsupported Bedrock model POSTs. For a custom endpoint, nest `with limit.protect(provider=provider, endpoint=endpoint):` inside the limit block. Use `protect` alone for the original route-specific behavior. Other HTTP libraries, direct Doctor probes and separate processes are outside this guard.

| Actor provider | Guard configuration |
| --- | --- |
| `openai-runtime` | Default base `https://api.openai.com/v1`. Declare other endpoints explicitly. |
| `bedrock-runtime` | Use the matching Bedrock route with IAM or API key authentication on the actor. |
| `ollama-runtime` | Default `http://127.0.0.1:11434`. Declare cloud and other endpoints explicitly. |
| `vllm-runtime` | Default `http://127.0.0.1:8000/v1`. Match the API path for custom endpoints. |

A caller timeout can leave a worker running. Keep its protection in place. Review [provider scope and transport rules](https://github.com/JacoboGGLeon/agentic_wallet/blob/main/PORTABILITY.md) before using custom clients or parallel workers.

## Integrations

### Capture and recover on S3

Define these functions in a notebook with an approved storage session. They only contact AWS when called. Supply a dedicated prefix and a deterministic System. Use the same storage scope for reading in a second kernel.

```python
import agentic_wallet as walletkit

def save_invoice(system, invoice, prefix, storage_session):
    with walletkit.capture(s3=prefix, session=storage_session) as wallet:
        result = system.run(invoice)
        assert wallet.execution(result.execution_id).evidence() == result.evidence()
        return result.execution_id

def read_invoice(prefix, storage_session, execution_id):
    reader = walletkit.open(s3=prefix, session=storage_session)
    return reader.execution(execution_id).evidence()
```

For an exchange across identities, [export and verify selected evidence](https://github.com/JacoboGGLeon/agentic_wallet/blob/main/PORTABILITY.md). Sharing a file does not merge counters or grant IAM permissions. Evidence can contain business inputs, model outputs and errors. Review what you store or share. Wallet does not automatically redact or sign records.

### Inspect runs in the monitor

The optional Streamlit dashboard reads the configured store. Start it from the same directory as the example. The configuration command persists a default destination. Use a separate `AGENTIC_WALLET_CONFIG` file for this exercise and remove any S3 override from the test environment.

```bash
agentic-wallet configure --path ./my-wallet --timezone UTC
agentic-wallet doctor
agentic-wallet monitor --port 8767
```

Stop the server with Ctrl+C. From a notebook, use `monitor = reader.monitor()` and call `monitor.stop()` when finished. A remote proxy may require a base URL.

## CLI and authoring Skill

Systems Doctor reports SDK dependencies and provider configuration offline by default. Wallet Doctor resolves storage identity and prints JSON without enabling capture. S3 diagnostics may call AWS. The legacy `Destino S3` key can also contain a local file URI.

Copy the complete [Wallet authoring Skill](https://github.com/JacoboGGLeon/agentic_wallet/tree/main/skills/agentic-wallet) into a fresh project’s `.agents/skills/` directory. Pair it with the Systems Skill exported from your matching SDK. Installing the wheel alone does not register a Skill with an assistant.

## Tutorials

1. [Build a System](https://github.com/JacoboGGLeon/agentic_systems/blob/main/docs/ONBOARDING_FIRST_RUN.md) with a graph and a runtime.
2. [Explore the receiving notebook](https://github.com/JacoboGGLeon/agentic_wallet/blob/main/examples/Recepciones_Cuatro_Soluciones_Agentic_Wallet.ipynb) to compare four approaches.
3. [Choose storage and a provider guard](https://github.com/JacoboGGLeon/agentic_wallet/blob/main/PORTABILITY.md) before enabling any live workload.

## Documentation

[API and CLI](https://github.com/JacoboGGLeon/agentic_wallet/blob/main/API.md) · [Storage and budgets](https://github.com/JacoboGGLeon/agentic_wallet/blob/main/PORTABILITY.md) · [Changes in 1.5.0](https://github.com/JacoboGGLeon/agentic_wallet/blob/main/CHANGELOG.md) · [Testing](https://github.com/JacoboGGLeon/agentic_wallet/blob/main/TESTING.md)

## Quality gate

[CI runs](https://github.com/JacoboGGLeon/agentic_wallet/actions/workflows/ci.yml) cover Windows and Linux, notebook execution and browser checks. Synthetic AWS and provider tests exercise the adapter. Confirm access separately for each real deployment.

## Design principles

- Record failed executions alongside successful runs.
- Reopen a store for reading without enabling capture.
- Count attempts across sessions and inspect the remaining allowance.
- Keep inference credentials separate from storage access.

## Contact

[Report a reproducible issue](https://github.com/JacoboGGLeon/agentic_wallet/issues) · [Project repository](https://github.com/JacoboGGLeon/agentic_wallet) · [Author](https://www.linkedin.com/in/jacoboggleon/)

## Historical ADA validation

The [dated report](https://github.com/JacoboGGLeon/agentic_wallet/blob/main/VALIDATION_ADA_2026-12-17.md) covers Wallet 1.4.1 with Systems 2.1.11. Earlier failed cases remain in that record. A later pair needs its own corporate validation.
