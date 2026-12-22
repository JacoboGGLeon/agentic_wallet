# Advanced tutorial 2 - Recover the invoice trail

Use Systems 2.2.0 and Wallet 1.5.0. The example rebuilds the quantity checks in a separate exercise.

### Level 1 — Five minutes before you log off

Maya from Finance has a favor to ask.

> “I'm taking this to the morning meeting. Can I open the original numbers on my own?”

Rewind to yesterday's first delivery. You were billed for 100 units at $25 each. Only 92 arrived. This time you'll keep the first calculation as soon as you make it.

*Start in a fresh directory with the paired wheels. Save Levels 1 through 3 as `audit.py`. This shorter version of the [Systems investigation](https://github.com/JacoboGGLeon/agentic_systems/blob/main/docs/INVOICE_AUDIT.md) follows the quantities. It runs offline.*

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
    print(f"Saved the first finding: ${result.data['disputed_usd']}.")
```

```text
Saved the first finding: $200.
```

### Level 2 — One invoice becomes a batch

Two more receiving slips land on your desk. The first says 98 units arrived. The other says 90. Both invoices bill 100. Maya wants to review the day's discrepancies together as soon as they reach $250.

You gather all three deliveries in an Environment. The first invoice is part of the batch, so its standalone calculation stays separate from the running total.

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

### Level 3 — A correction arrives just before closing

The supplier has promised to ship replacements on Friday. Then someone submits a corrected count of **−1**. You want Maya to see why the correction failed as well as where the batch stopped.

Activate Wallet once. Run the batch and the correction. Save their IDs so Maya can open the exact records even if the night shift adds more.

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

Run `python audit.py`. You can close Python now. Maya has two IDs in `invoice-ids.txt`. Wallet has the original Tool run, the batch and the failed correction.

### Level 4 — The next morning, the kernel is empty

Maya opens the notebook. All the variables are gone. She still has the Wallet directory and your two IDs.

She saves this as `review.py` and runs `python review.py` from the same directory under the same storage identity. Watch what she can recover without importing your invoice code.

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
print(" + ".join(f"${amount}" for amount in amounts), "=", f"${sum(amounts)}")
```

```text
$200 + $50 = $250
```

There it is. The second truck was short by two units. Maya can point to both calculations in the saved lineage. The third invoice never ran.

### Level 5 — Did the rejected correction change the total?

Maya appends this block to `review.py` to check which runs belong together.

```python
latest = reader.latest()
assert latest is not None
history = reader.history()
assert history.total >= 3
history.show()
reader.usage().show()
```

In the fresh directory, the first pass shows **three records**. The rejected count has its own error record. The two calculations that made up $250 belong to the batch. The original $200 check appears separately, so adding up every record would double-count the first delivery.

Use `reader.latest(name=..., status=...)` for the newest matching root by start time. Empty queries return `None`. An execution can be incomplete. If its evidence cannot round-trip through the installed SDK, `execution.result()` raises `walletkit.CaptureError`. Inspect `execution.evidence()` for the saved snapshot.

History counts unique root executions. Select an execution to inspect nested participants without counting their usage a second time. Capture supports Agent, System, Environment and Eval runs, including compiled executions.

### Level 6 — How many requests did the morning meeting cost?

Maya has four model requests available for following up with suppliers. She wants to know how many are left after opening yesterday's records.

Append this block to `audit.py` and run it again. You'll add three more local records. The budget persists across runs.

```python
with walletkit.capture(path="./my-wallet") as wallet:
    budget = wallet.budget(name="invoice-demo-v1", limit=4)
    before = budget.used()
    budget.check_available()
    assert budget.remaining() == 4 - before
    assert budget.used() == before
    budget.status().show()
    print(f"Requests remaining: {budget.remaining()}")
```

```text
Requests remaining: 4
```

All four are still available. Maya walks into the meeting with the original counts, the failed correction and an explanation for every dollar. She hasn't spent a single model request.

A budget name identifies a persistent counter in its scope. Reopening that budget preserves previous usage. A check only observes capacity. Each matching request under protection reserves a slot before sending, including attempts that fail or retry.

```mermaid
flowchart LR
    accTitle: Retries consume request slots and reading evidence consumes none
    A["Start 0/4"] --> B["Failure 1/4"]
    B --> C["Retry succeeds 2/4"]
    C --> D["Read evidence 2/4"]
```

The diagram illustrates accounting. The offline example sends zero requests. A request cap does not bound tokens, cost or latency.
