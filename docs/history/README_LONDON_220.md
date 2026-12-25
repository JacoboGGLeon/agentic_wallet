# Agentic Wallet

<p align="center">
  <img src="https://raw.githubusercontent.com/JacoboGGLeon/agentic_wallet/main/Agentic_Systems_Wallet_1.4.2/library/agentic_wallet/assets/agentic-systems-wallet.png" alt="Agentic Wallet" width="360">
</p>

<p align="center">
  <a href="https://pypi.org/project/agentic-wallet/"><img src="https://img.shields.io/pypi/v/agentic-wallet" alt="Latest version on PyPI"></a>
  <a href="https://github.com/JacoboGGLeon/agentic_wallet/blob/main/API.md"><img src="https://img.shields.io/badge/Python-3.11%20%E2%80%93%203.14-blue" alt="Python 3.11 through 3.14"></a>
  <a href="https://github.com/JacoboGGLeon/agentic_wallet/actions/workflows/ci.yml"><img src="https://github.com/JacoboGGLeon/agentic_wallet/actions/workflows/ci.yml/badge.svg?branch=main" alt="Quality on main"></a>
  <a href="https://github.com/JacoboGGLeon/agentic_wallet/actions/workflows/mutation.yml"><img src="https://github.com/JacoboGGLeon/agentic_wallet/actions/workflows/mutation.yml/badge.svg?branch=main" alt="Mutation tests on main"></a>
</p>

**Keep an execution record after Python exits and put a persistent limit on model requests.** Agentic Wallet captures runs from [Agentic Systems](https://github.com/JacoboGGLeon/agentic_systems) in a local directory or Amazon S3. Look up a run by ID, inspect its nested evidence and account for retries across sessions.

**One breakfast, two Wallets.** Marisol wants to remember what she ordered. Tomás wants to know what it cost his bakery to understand her.

[Install](#installation) · [Build the example](#from-zero-to-hero) · [Storage](#two-storage-patterns) · [Tutorials](#tutorials) · [API](https://github.com/JacoboGGLeon/agentic_wallet/blob/main/API.md) · [CLI](https://github.com/JacoboGGLeon/agentic_wallet/blob/main/API.md#cli) · [Skill](https://github.com/JacoboGGLeon/agentic_wallet/blob/main/skills/agentic-wallet/SKILL.md) · [Download ChatGPT/Codex Skill (.zip)](https://raw.githubusercontent.com/JacoboGGLeon/agentic_wallet/main/downloads/agentic-wallet-skill-1.5.0.zip)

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

<!-- london-start -->
### Chapter II · The invisible receipt

Last Saturday, Marisol left a Mexican bakery in London with a loaf of *pan de muerto* and six small conchas. This Saturday, her flatmates are coming along.

“What were those little ones called again?”

Across town, Tomás is planning the next batch. The till tells him how many pastries he sold. He wants to know why the smaller ones made such a difference.

You can open both histories. Each of them needs only one.

[Read the original conversation in Agentic Systems](https://github.com/JacoboGGLeon/agentic_systems#from-zero-to-hero)

```mermaid
flowchart TD
    accTitle: Two readers recover different parts of the same Saturday order
    O[Order LON-0211] --> P[Project customer fields]
    O --> B[Project shop fields]
    P --> M[(Personal Wallet)]
    B --> T[(Business Wallet)]
    M --> A[Marisol recalls the basket]
    T --> D[Tomás compares offers and usage]
    A --> R[Reader reconciles the two receipts]
    D --> R
```

### Saturday · Save what each person needs

In a fresh directory, run this self-contained replay once with the paired packages. The figures come from the London example. Select fields **before** capture because a Tool's inputs are part of its evidence.

```python
from pathlib import Path
import agentic_systems as toolkit
import agentic_wallet as walletkit

@toolkit.tool
def receipt(folio: str, details: dict) -> dict:
    """Save one participant's view of the approved basket."""
    return {"folio": folio, **details}

views = {
    "personal": {"vanilla_minis": 3, "chocolate_minis": 3,
                 "traditional_loaf": 1, "fee": 1260, "total": 26460},
    "business": {"offers_pence": [1200, 1050], "accepted_pence": 1050},
}
for role, details in views.items():
    with walletkit.capture(path=f"./{role}"):
        run = receipt.run({"folio": "LON-0211", "details": details})
    assert run.ok
    Path(f"{role}.id").write_text(run.execution_id, encoding="utf-8")
```

### A week later · Close Python first

Start another Python process in the same directory. The original Tool can stay in last week’s script.

```python
from pathlib import Path
import agentic_wallet as walletkit

def recall(role):
    reader = walletkit.open(path=f"./{role}")
    key = Path(f"{role}.id").read_text(encoding="utf-8")
    return reader.execution(key).result().data

hers = recall("personal")
shop = recall("business")
assert hers["folio"] == shop["folio"]
assert shop["accepted_pence"] * 24 + hers["fee"] == hers["total"]
print(hers["vanilla_minis"], "vanilla minis and", hers["chocolate_minis"], "chocolate minis")
print(f"GBP {shop['accepted_pence'] / 100:.2f} plus the card fee came to MXN {hers['total'] / 100:.2f}")
```

```text
3 vanilla minis and 3 chocolate minis
GBP 10.50 plus the card fee came to MXN 264.60
```

The regulars would have put Marisol 2.40 pesos over budget. The minis kept six places at the table. In the [full walkthrough](https://github.com/JacoboGGLeon/agentic_wallet/blob/main/examples/Two_Wallets.ipynb), a fresh quote at 25 pesos to the pound comes to **275.63 MXN**. Remembering a basket never authorizes a second order.

### What did it cost to understand her?

The business Wallet also holds a digital receipt. A Tool multiplies recorded input and output tokens by separate rates. The two live runs below used the same script. Each made two model requests. Reopening the receipts made zero.

| Run | Input tokens | Output tokens | Estimated inference USD |
| --- | ---: | ---: | ---: |
| Offline fixture | 0 | 0 | 0 |
| OpenAI GPT-4.1 mini | 1,045 | 48 | 0.0004948 |
| Bedrock Nova Pro | 1,097 | 85 | 0.0011496 |

The example uses reference rates per million input and output tokens of $0.40 and $1.60 for [OpenAI](https://developers.openai.com/api/docs/models/gpt-4.1-mini), and $0.80 and $3.20 for [Nova Pro](https://aws.amazon.com/blogs/machine-learning/prompting-for-the-best-price-performance/). Estimates exclude storage and compute. The two local folders illustrate separate records under one identity. Enforce access with filesystem permissions or IAM in a real deployment.

**What can you see in a receipt?** Give each operation you want to inspect its own Graph node in Systems. Calling one Tool inside another does not add a node to the outer graph. Wallet lets you follow the recorded steps. In the [notebook](https://github.com/JacoboGGLeon/agentic_wallet/blob/main/examples/Two_Wallets.ipynb), a Skill groups three independent Tools so you can choose a question without running a whole audit.

### The next Saturday

Tomás has added a line to the menu. *Pan de muerto. Orange blossom, sugar and little bones made of dough.*

Marisol takes a photo for her brother in Mexico. Last week he sent her a picture of the family’s bread. This week he’s the one asking, “Where’s mine?”
<!-- london-end -->

<details>
<summary>Earlier tutorial · Three orders at the eight-concha counter</summary>

The following independent exercises use different prices and receipts. Start in a new directory.

### The first receipt of the day

The owner lays a handwritten ticket on the counter. Four conchas, 73 pesos. Yesterday's cashier remembers charging 72. Python has restarted. Can you see what the bakery actually calculated?

If you saved the shift in [Agentic Systems](https://github.com/JacoboGGLeon/agentic_systems#from-zero-to-hero), keep `receipt.txt` and `my-wallet` in place. **Go straight to the reader below.** The ID on the receipt selects the first order even if more have come in since.

<details>
<summary>Starting here? Create the three orders once, offline.</summary>

In a fresh directory with the paired packages, save the following as `bakery.py` and run `python bakery.py`. Each example starts with eight conchas priced at 18 pesos. The capture block keeps all three decisions. Close Python after you see `3 orders saved`.

```python
import agentic_systems as toolkit

@toolkit.tool
def prepare(quantity: int) -> dict:
    """Record a prepared order."""
    return {"quantity": quantity, "status": "ready"}

from pydantic import BaseModel

class Order(BaseModel):
    quantity: int | None = None
    status: str = "new"
    total: int = 0

@toolkit.tool(input_schema=Order)
def check(order: Order, *, context: toolkit.Context) -> dict:
    """Check availability before promising an order."""
    n = order.quantity
    if n is None or n <= 0:
        return {"status": "ask"}
    if n > context.data["stock"]:
        return {"status": "ask owner"}
    return {"status": "confirmed", "total": n * context.data["price"]}

morning = toolkit.Context({"price": 18, "stock": 8})

inventory = toolkit.Graph(Order)
inventory.add_node("check", check)
inventory.add_edge(toolkit.START, "check")
inventory.add_edge("check", toolkit.END)
stock = toolkit.Agent("Inventory", graph=inventory,
                      skills=(toolkit.skill(name="availability", tools=(check,)),))

flow = toolkit.Graph(Order)
flow.add_node("inventory", stock)
flow.add_node("prepare", prepare)
flow.add_edge(toolkit.START, "inventory")
flow.add_conditional_edges("inventory",
    lambda order: "prepare" if order.status == "confirmed" else toolkit.END,
    ["prepare", toolkit.END])
flow.add_edge("prepare", toolkit.END)
bakery = toolkit.System("bakery", graph=flow, context=morning)

def save_shift():
    from pathlib import Path
    import agentic_wallet as walletkit

    with walletkit.capture(path="./my-wallet") as wallet:
        for n in (4, None, 12):
            order = bakery.run({"quantity": n})
            if n == 4:
                Path("receipt.txt").write_text(order.execution_id, encoding="utf-8")
        print(wallet.history().total, "orders saved")

save_shift()
```

</details>

### Open yesterday's order

Save this as `review.py` and run `python review.py` in the same directory under the same storage identity. You only need the receipt, Wallet and the installed SDK. The bakery code can stay closed.

```python
from pathlib import Path
import agentic_wallet as walletkit

reader = walletkit.open(path="./my-wallet")
receipt = Path("receipt.txt").read_text(encoding="utf-8")
execution = reader.execution(receipt)
order = execution.result()
print(order.data["quantity"], "conchas /", order.data["total"], "MXN")
```

```text
4 conchas / 72 MXN
```

The handwritten total is off by one peso. The record tells you what the system calculated. To confirm what changed hands, you'd still need the till.

### Did the baker make twelve more?

The owner remembers another customer asking for twelve. There were only eight on the shelf. Append this to `review.py`. In the fresh example, the last order is the request for twelve.

```python
def show_route(result):
    calls = [s["title"] for s in result.lineage().to_dict()["steps"]
             if s["kind"] == "tool"]
    print(result.data["status"], "/", " -> ".join(calls))

show_route(order)
show_route(reader.latest().result())
```

```text
ready / check -> prepare
ask owner / check
```

The second route ends at Inventory. Nobody recorded a preparation for twelve. One customer never said how many they wanted. You'll find that request between the other two in the history.

```mermaid
flowchart TD
    accTitle: Three saved decisions and only one preparation
    W[Wallet history] --> A[Four conchas]
    W --> B[No quantity]
    W --> C[Twelve conchas]
    A --> D[Prepared for 72 pesos]
    B --> E[Ask how many]
    C --> F[Ask the owner]
```

### What did the shift cost?

Append the last two lines and run `review.py` again.

```python
usage = reader.usage().to_dict()
print(usage["execution_count"], "orders /", usage["model_requests"], "model calls")
```

```text
3 orders / 0 model calls
```

All three orders used quantities supplied directly to Python. Reading the records leaves the totals unchanged.

**What changes when the cashier understands natural language?** In the original bakery notebook, Wallet 1.4.1 captured 12 root executions with Systems 2.1.11 in personal SageMaker Studio. They included four structured orders, five requests to Amazon Nova Pro, one Environment and two Evals. One Eval deliberately expected 73 pesos and failed. Reopening the first text order in a new process still showed 72 pesos.

| Recorded in that run | Result |
| --- | ---: |
| Model requests before and after readback | 5 → 5 |
| Input tokens | 783 |
| Output tokens | 75 |
| Total tokens | 858 |

### Give tomorrow's cashier a limit

Five people asked for bread in their own words. The owner wants to allow five model attempts next shift, including retries. Run this block separately. It checks capacity without spending a slot.

```python
import agentic_wallet as walletkit

with walletkit.capture(path="./my-wallet") as wallet:
    budget = wallet.budget(name="morning-shift", limit=5)
    budget.check_available()
    print("Attempts remaining:", budget.remaining())
```

```text
Attempts remaining: 5
```

Reuse the same budget name to keep the counter across restarts. A retry after a failed request spends a second slot. A request limit does not cap dollars or tokens.

```mermaid
flowchart LR
    accTitle: A failed request and a retry spend two slots and readback leaves three
    A[5 left] -->|Failure| B[4 left]
    B -->|Retry| C[3 left]
    C -->|Read receipt| D[3 left]
```

[Open the monitor](#inspect-runs-in-the-monitor) to explore the shift. For a batch with a stop rule and a rejected correction, try the [advanced invoice investigation](https://github.com/JacoboGGLeon/agentic_wallet/blob/main/INVOICE_AUDIT.md).

</details>

## Runtime and providers

The following helper defines a guarded operation. Calling it with a model-backed actor can spend real requests. Configure the actor separately, agree on the budget first and keep protection active until the workers finish.

```python
def run_with_limit(wallet, actor, prompt):
    limit = wallet.budget(name="morning-shift", limit=5)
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

def save_order(system, order, prefix, storage_session):
    with walletkit.capture(s3=prefix, session=storage_session) as wallet:
        result = system.run(order)
        assert wallet.execution(result.execution_id).evidence() == result.evidence()
        return result.execution_id

def read_order(prefix, storage_session, execution_id):
    reader = walletkit.open(s3=prefix, session=storage_session)
    return reader.execution(execution_id).evidence()
```

For an exchange across identities, [export and verify selected evidence](https://github.com/JacoboGGLeon/agentic_wallet/blob/main/PORTABILITY.md). Sharing a file does not merge counters or grant IAM permissions. Evidence can contain business inputs, model outputs and errors. Review what you store or share. Wallet does not automatically redact or sign records.

<details>
<summary>Earlier tutorial · Ana and the 14.40 peso card fee</summary>

### Where did the extra 14.40 pesos come from?

In [Ana’s London order](https://github.com/JacoboGGLeon/agentic_systems#give-me-media-docena-please), the till showed £12 for one pan de muerto and six conchas. Her phone showed 288 pesos. The card estimate was 302.40. The next morning, as she puts her grandmother’s photograph beside the pan de muerto, she asks, “Did you charge me for another concha?”

Save the `london.py` block from Systems in this directory. Capture the original quote in its own wallet so the three orders from the Mexican bakery stay together.

```python
from pathlib import Path
import agentic_wallet as walletkit
from london import london_quote, terms

with walletkit.capture(path="./london-wallet"):
    estimate = london_quote.run({"loaves": 1, "conchas": 6}, context=terms)
    Path("quote.txt").write_text(estimate.execution_id, encoding="utf-8")
```

Close Python. In a new process, open the saved quote without calling the Tool or looking up today’s exchange rate.

```python
from pathlib import Path
import agentic_wallet as walletkit

archive = walletkit.open(path="./london-wallet")
saved = archive.execution(Path("quote.txt").read_text(encoding="utf-8")).result()
bill = saved.data
print(f'{bill["base"]/100:.2f} MXN + {bill["fee"]/100:.2f} fee = {bill["total"]/100:.2f} MXN')
```

```text
288.00 MXN + 14.40 fee = 302.40 MXN
```

The difference was the simulated card fee. This record explains the original quote. To establish what Ana actually paid for five conchas, you would need the payment receipt.

</details>

### Inspect runs in the monitor

The optional Streamlit dashboard reads the configured store. Start it from the same directory as the example. The configuration command persists a default destination. Use a separate `AGENTIC_WALLET_CONFIG` file for this exercise and remove any S3 override from the test environment.

```bash
agentic-wallet configure --path ./my-wallet --timezone UTC
agentic-wallet doctor
agentic-wallet monitor --port 8767
```

Stop the server with Ctrl+C. From a notebook, use `monitor = reader.monitor()` and call `monitor.stop()` when finished. A remote proxy may require a base URL.

## CLI and authoring Skill

**[Download the Agentic Wallet 1.5.0 Skill for ChatGPT or Codex (.zip)](https://raw.githubusercontent.com/JacoboGGLeon/agentic_wallet/main/downloads/agentic-wallet-skill-1.5.0.zip)**

The ZIP guides your assistant. Install the [Python packages](#installation) separately. Check the active environment with `python -m pip show agentic-systems agentic-wallet` or `%pip show agentic-systems agentic-wallet` in a notebook. This guide targets Wallet 1.5.0 with Systems 2.2.0.

Systems Doctor reports SDK dependencies and provider configuration offline by default. Wallet Doctor resolves storage identity and prints JSON without enabling capture. S3 diagnostics may call AWS. The legacy `Destino S3` key can also contain a local file URI.

Copy the complete [Wallet authoring Skill](https://github.com/JacoboGGLeon/agentic_wallet/tree/main/skills/agentic-wallet) into a fresh project’s `.agents/skills/` directory. Pair it with the Systems Skill exported from your matching SDK. Installing the wheel alone does not register a Skill with an assistant.

## Tutorials

[Run the London bakery notebook](https://github.com/JacoboGGLeon/agentic_wallet/blob/main/examples/Two_Wallets.ipynb) with the paired packages in a fresh kernel.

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
