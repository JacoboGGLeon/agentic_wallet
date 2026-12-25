# Agentic Wallet

<p align="center">
  <img src="https://raw.githubusercontent.com/JacoboGGLeon/agentic_wallet/main/Agentic_Systems_Wallet_1.4.2/library/agentic_wallet/assets/agentic-systems-wallet.png" alt="Agentic Wallet" width="220">
</p>

<p align="center">
  <a href="https://pypi.org/project/agentic-wallet/"><img src="https://img.shields.io/pypi/v/agentic-wallet" alt="Latest version on PyPI"></a>
  <a href="https://github.com/JacoboGGLeon/agentic_wallet/blob/main/API.md"><img src="https://img.shields.io/badge/Python-3.11%20%E2%80%93%203.14-blue" alt="Python 3.11 through 3.14"></a>
  <a href="https://github.com/JacoboGGLeon/agentic_wallet/actions/workflows/ci.yml"><img src="https://github.com/JacoboGGLeon/agentic_wallet/actions/workflows/ci.yml/badge.svg?branch=main" alt="Quality on main"></a>
  <a href="https://github.com/JacoboGGLeon/agentic_wallet/actions/workflows/mutation.yml"><img src="https://github.com/JacoboGGLeon/agentic_wallet/actions/workflows/mutation.yml/badge.svg?branch=main" alt="Mutation tests on main"></a>
</p>

**Keep the evidence, not just the answer.**

Build your system with Agentic Systems. Capture its executions with Agentic Wallet, reopen them after the original process ends, inspect their evidence and check resource usage without running the agent again.

[The grammar](#the-wallet-grammar) · [Installation](#installation) · [First Wallet](#1-your-first-wallet) · [Monitor](#wallet-monitor) · [API](https://github.com/JacoboGGLeon/agentic_wallet/blob/main/API.md)

## Why Agentic Wallet

Last Saturday Marisol accepted a breakfast quote of **264.60 MXN** at Ken's bakery in Tokyo. A week later, Ken wants to know why the smaller rolls fitted her budget. Marisol wants to remember what she ordered. A chat answer alone cannot show which operations produced the price.

Wallet gives the application persistent execution history. Capture is explicit; Wallet records successes and failures, gives you a way to recover them by execution ID, and lets you inspect their usage. Wallet is not a payment processor or an access-control boundary.

<details>

<summary>Explore how Systems and Wallet work together</summary>

```mermaid
flowchart TD
    accTitle: Capture a System and reopen the recorded result
    I["Customer order"] --> S["Agentic Systems<br/>Reception + Pricing"]
    S --> R["RunResult<br/>Output + Tools + lineage"]
    R --> C["Agentic Wallet<br/>Capture"]
    C --> L[("Local directory")]
    C -. authorized .-> A[("S3 prefix")]
    L --> E["Execution ID"]
    A --> E
    E --> Q["Reopen history<br/>No model call"]
    Q --> V["Read evidence + usage"]
    classDef sys fill:#dbeafe,stroke:#60a5fa,color:#1e3a8a
    classDef wallet fill:#ede9fe,stroke:#8b5cf6,color:#4c1d95
    classDef evidence fill:#dcfce7,stroke:#4ade80,color:#14532d
    class S,R sys
    class C,L,A,E wallet
    class Q,V evidence
```

</details>

## The Wallet grammar

Wallet is the entry point. Its objects are useful independently: capture writes an execution, history finds it, execution restores a Systems RunResult, usage summarizes what happened, and a bound budget controls supported inference attempts. The same API accepts a local path or an authorized S3 destination.

### Open or capture

| API | What it does and how to use it |
| --- | --- |
| **configure** | Save a default destination and time zone.<br>`walletkit.configure(path="./shop")` |
| **Wallet** | Create a writable handle; capture stays off.<br>`walletkit.Wallet(path="./shop")` |
| **activate** | Capture across the current process until deactivated.<br>`walletkit.activate(path="./shop")` |
| **capture** | Capture a single scoped block.<br>`with walletkit.capture(path="./shop") as wallet:` |
| **open** | Read stored records without starting capture.<br>`walletkit.open(path="./shop")` |

Use exactly one storage destination: path= for local storage or s3= for S3. For a scoped block, use capture; for process-wide capture, use activate and then wallet.deactivate(). configure changes your saved defaults and is optional. It is not needed in the walkthrough.

### Read, govern and inspect

| API | What it does and how to use it |
| --- | --- |
| **Wallet / History** | Browse and filter recorded executions.<br>`wallet.history(limit=5)` |
| **Wallet / Execution** | Recover a particular run by ID.<br>`wallet.execution(execution_id)` |
| **Wallet / Execution** | Find the most recent matching run; can return None.<br>`wallet.latest()` |
| **Execution / RunResult** | Recover the original structured result without executing.<br>`execution.result()` |
| **Execution / evidence** | Inspect the saved result and Tool activity.<br>`execution.evidence()`<br>`execution.activity()` |
| **Wallet / Usage** | Summarize observed model requests and tokens.<br>`wallet.usage(group_by="name")` |
| **Wallet / Budget** | Get or create a persistent request allowance.<br>`wallet.budget(name="shift", limit=5)` |
| **Budget / BudgetStatus** | Read the allowance without consuming it.<br>`budget.status()` |
| **Wallet / RecordReceipt** | Save a custom record, distinct from an execution.<br>`wallet.record(kind="note", payload={"folio": folio})` |
| **Wallet / Monitor** | Open a read-only dashboard and stop it when finished.<br>`wallet.monitor()` |

History, Execution, Usage and BudgetStatus expose show() for human-readable views and to_dict() / to_json() for application code. History also supports pagination; Execution gives you input and output; Budget supports remaining(), check_available() and protect(provider=..., endpoint=...). A recovered RunResult belongs to Agentic Systems. Storage identity, record receipts and errors are supporting values, not separate workflow stages.

## Two readers, one order

Ken's business Wallet keeps the actual System execution. Marisol's personal Wallet keeps only the accepted receipt fields. Both records share a folio, not an execution ID. Real deployments control access through filesystem permissions or IAM; two directories do not create two security principals.

**What we will prove:** how the System arrived at the 264.60 MXN offer, which items Marisol accepted, and how another System can use Wallet to recover and reconcile both records without repeating the original workload.

## Installation

Get started with Python 3.11–3.14:

```bash
python -m pip install agentic-wallet
```

**Version for this tutorial: Agentic Wallet 1.5.0 + Agentic Systems 2.2.0.** If your index installs earlier versions, use the matching wheels from the GitHub releases.

```bash
python -m pip install ./agentic_systems-2.2.0-py3-none-any.whl ./agentic_wallet-1.5.0-py3-none-any.whl
```

The Python API is sufficient for the main walkthrough. Add the optional `monitor` extra for the dashboard. In Jupyter, use `%pip` in the active kernel and confirm the imported versions. No API key is required for this local example.

## From Zero to Hero

### Chapter II · The invisible receipt

The story continues from the [Agentic Systems chapter I](https://github.com/JacoboGGLeon/agentic_systems/blob/main/README.md#from-zero-to-hero). Prices and approval are simulated. There is no payment or external storage in the main walkthrough.

### 1. Your first Wallet

Systems executes the application. Wallet retains its evidence. Start with the two libraries.

<details>

<summary>See the connections · Two local Wallet handles</summary>

```mermaid
flowchart TD
 accTitle: One workspace, two independent histories
 W["Fresh local workspace"] --> B["Business path"]
 W --> P["Personal path"]
 B --> BW["Wallet · Ken"]
 P --> PW["Wallet · Marisol"]
 BW --> H1["History · 0 executions"]
 PW --> H2["History · 0 executions"]
 class BW,PW wallet
 class H1,H2 evidence
 classDef wallet fill:#ede9fe,stroke:#8b5cf6,color:#4c1d95
 classDef tool fill:#dbeafe,stroke:#60a5fa,color:#1e3a8a
 classDef evidence fill:#dcfce7,stroke:#4ade80,color:#14532d
 classDef fail fill:#fee2e2,stroke:#ef4444,color:#991b1b
```

</details>

```python
import agentic_systems as toolkit
import agentic_wallet as walletkit
```

<details>

<summary>Prepare the local workspace</summary>

This setup only creates a fresh local workspace and checks the required versions. Run it once for every walkthrough; it does not activate capture.

```python
from pathlib import Path
from tempfile import mkdtemp

assert toolkit.__version__ == "2.2.0"
assert walletkit.__version__ == "1.5.0"

workspace = Path(mkdtemp(prefix="tokyo_wallet_", dir=Path.cwd()))
business_path = workspace / "business"
personal_path = workspace / "personal"
```

</details>

Create one Wallet for Ken's business and one for Marisol. A Wallet handle does not by itself activate capture.

```python
business = walletkit.Wallet(path=business_path)
personal = walletkit.Wallet(path=personal_path)

print(f"Business Wallet: {business.history().total} executions.")
print(f"Personal Wallet: {personal.history().total} executions.")
```

```text
Business Wallet: 0 executions.
Personal Wallet: 0 executions.
```

### 2. Capture the System, not just its answer

The approved Systems tutorial creates the `bakery` System. To run this chapter independently, the collapsed block contains its original declarations, without demonstration runs. Reception uses reviewed Python interpretations, not a live model. The original Graph and pricing rules remain unchanged.

<details>

<summary>See the connections · Capture the original System</summary>

```mermaid
flowchart TD
 accTitle: The business Wallet preserves the full recorded execution
 I["Confirmed order + folio"] --> C["Recorded bakery order · System"]
 C --> B["Bakery · Reception then Pricing"]
 B --> O["RunResult · 264.60 MXN"]
 O --> CAP["Scoped capture"]
 CAP --> W[("Business Wallet")]
 class C,B tool
 class CAP,W wallet
 class O evidence
 classDef wallet fill:#ede9fe,stroke:#8b5cf6,color:#4c1d95
 classDef tool fill:#dbeafe,stroke:#60a5fa,color:#1e3a8a
 classDef evidence fill:#dcfce7,stroke:#4ade80,color:#14532d
 classDef fail fill:#fee2e2,stroke:#ef4444,color:#991b1b
```

</details>

<details>

<summary>Prepare the Bakery System from chapter I</summary>

```python
@toolkit.tool
def subtotal(count: int, unit_yen: int, baguette_yen: int) -> dict:
    """Price the basket using whole yen."""
    return {"yen": baguette_yen + count * unit_yen}

rules = toolkit.Context(
    {
        "menu": {"baguette": 600, "regular": 300, "mini": 250},
        "currencies": {
            "MXN": {
                "units_per_100_yen": 1200,
                "fee_percent": 5,
                "decimals": 2,
            },
            "JPY": {
                "units_per_100_yen": 100,
                "fee_percent": 0,
                "decimals": 0,
            },
            "EUR": {
                "units_per_100_yen": 60,
                "fee_percent": 0,
                "decimals": 2,
            },
            "sats": {
                "units_per_100_yen": 600,
                "fee_percent": 0,
                "decimals": 0,
            },
        },
    }
)


@toolkit.tool
def convert(yen: int, rate: int, fee_percent: int) -> dict:
    """Convert to the destination's smallest unit, rounding to a whole unit."""
    base = (yen * rate + 50) // 100
    fee = (base * fee_percent + 50) // 100
    return {"fee": fee, "total": base + fee}

@toolkit.tool
def explain_offer(
    count: int,
    size: str,
    currency: str,
    total: int,
    limit: int,
    decimals: int,
    verified: bool,
) -> dict:
    """Explain the verified price or hold a basket that costs too much."""
    scale = 10**decimals
    price_text = f"{total / scale:,.{decimals}f} {currency}"
    if total > limit:
        return {
            "summary": f"Even the minis cost {price_text}. Please choose another basket.",
            "decision": "hold",
        }
    if not verified:
        return {
            "summary": "Please ask the baker to check this quote.",
            "decision": "hold",
        }
    left = f"{(limit - total) / scale:,.{decimals}f} {currency}"
    return {
        "summary": f"Baguette + {count} {size} rolls · {price_text} · {left} left",
        "decision": "offer",
    }

from pydantic import BaseModel


class Order(BaseModel):
    message: str = ""
    count: int = 0
    currency: str = ""
    limit: int = 0
    size: str = "regular"
    baguette_yen: int = 0
    unit_yen: int = 0
    rate: int = 0
    fee_percent: int = 0
    decimals: int = 0
    yen: int = 0
    fee: int = 0
    total: int = 0
    verified: bool = False
    status: str = ""
    decision: str = ""
    summary: str = ""

@toolkit.tool(input_schema=Order)
def prepare_order(order: Order, *, context: toolkit.Context) -> dict:
    """Read the shared rules only after required order details are known."""
    if (
        order.count <= 0
        or order.limit <= 0
        or order.currency not in context.data["currencies"]
    ):
        return {"status": "ask"}
    menu = context.data["menu"]
    terms = context.data["currencies"][order.currency]
    return {
        "status": "ready",
        "baguette_yen": menu["baguette"],
        "unit_yen": menu[order.size],
        "rate": terms["units_per_100_yen"],
        "fee_percent": terms["fee_percent"],
        "decimals": terms["decimals"],
    }


@toolkit.tool
def downsize() -> dict:
    """Change only the size, preserving the quantity."""
    return {"size": "mini"}


@toolkit.tool
def ask_details() -> dict:
    """Do not quote an incomplete or unsupported order."""
    return {
        "summary": "Please confirm the quantity, currency and budget.",
        "decision": "ask",
        "total": 0,
    }


@toolkit.tool
def check_amount(count: int, total: int, limit: int) -> dict:
    """Test whether a complete offer fits the given budget."""
    return {"allowed": count > 0 and 0 < total <= limit}


@toolkit.tool
def verify_offer(count: int, total: int, limit: int) -> dict:
    """Evaluate this proposal before the graph presents it."""
    report = toolkit.Eval(
        "Current offer",
        unit=check_amount,
        cases=(
            {
                "input": {
                    "count": count,
                    "total": total,
                    "limit": limit,
                },
                "expected": {"data": {"allowed": True}},
            },
        ),
    ).run()
    return {"verified": report.ok}


# Each operation has a name; the Graph will use those names explicitly.
pricing = toolkit.skill(
    name="pricing",
    tools=(
        prepare_order,
        subtotal,
        convert,
        downsize,
        verify_offer,
        explain_offer,
        ask_details,
    ),
    instructions="Preserve portions and show only a verified offer.",
)

prices = toolkit.Graph(Order)
for tool in pricing.tools:
    prices.add_node(tool.name, tool)


def after_prepare(order: Order):
    return "subtotal" if order.status == "ready" else "ask_details"


def after_conversion(order: Order):
    if order.total > order.limit:
        return (
            "downsize" if order.size == "regular" else "explain_offer"
        )
    return "verify_offer"


prices.add_edge(toolkit.START, "prepare_order")
prices.add_conditional_edges("prepare_order", after_prepare)
prices.add_edge("subtotal", "convert")
prices.add_conditional_edges("convert", after_conversion)
prices.add_edge("downsize", "prepare_order")
prices.add_edge("verify_offer", "explain_offer")
prices.add_edge("explain_offer", toolkit.END)
prices.add_edge("ask_details", toolkit.END)

till = toolkit.Agent(
    "Pricing", graph=prices, skills=(pricing,), context=rules
)

first = "A baguette and media docena of sweet rolls to share. Do you have minis?"

confirmed = (
    first + " Yes, those. Somos seis. Que no pase de trescientos pesos."
)

paraphrase = "One baguette and half a dozen rolls. Please keep it within 300 Mexican pesos."

yui = "バゲットを一つと、甘いパンを四つ。予算は二千円です。"

lea = "Une baguette et six petits pains sucrés, s’il vous plaît. J’ai douze euros."

sam = (
    "Can I pay in bitcoin? A baguette and two rolls. I have 8,000 sats."
)


class OrderDetails(BaseModel):
    count: int
    currency: str
    limit: int
    available: bool
    supported: bool


fixtures = {
    first: (6, "", 0, True, False),
    confirmed: (6, "MXN", 30000, True, True),
    paraphrase: (6, "MXN", 30000, True, True),
    yui: (4, "JPY", 2000, True, True),
    lea: (6, "EUR", 1200, True, True),
    sam: (2, "sats", 8000, True, True),
}


class Message(BaseModel):
    message: str


@toolkit.tool(input_schema=Message)
def reviewed_dialogue(request: Message) -> dict:
    """Replay known facts only. This mode does not demonstrate language understanding."""
    values = fixtures.get(request.message, (0, "", 0, False, False))
    return dict(zip(OrderDetails.model_fields, values))


reception = toolkit.Agent(
    "Reception fixtures",
    runtime=toolkit.runtime(provider="python-runtime"),
    skills=(
        toolkit.skill(
            name="reviewed_dialogue", tools=(reviewed_dialogue,)
        ),
    ),
)

class ServiceOrder(Order):
    available: bool = False
    supported: bool = False


team = toolkit.Graph(ServiceOrder)
team.add_node("reception", reception)
team.add_node("pricing", till)
team.add_node("ask_details", ask_details)


def after_reception(order: ServiceOrder):
    ready = (
        order.available
        and order.supported
        and order.count > 0
        and order.limit > 0
    )
    return "pricing" if ready else "ask_details"


team.add_edge(toolkit.START, "reception")
team.add_conditional_edges("reception", after_reception)
team.add_edge("pricing", toolkit.END)
team.add_edge("ask_details", toolkit.END)
bakery = toolkit.System("Bakery", graph=team, context=rules)
```

</details>

Wrap the existing System in a graph with a folio. Capture the full execution explicitly.

```python
class RecordedOrder(ServiceOrder):
    folio: str

register = toolkit.Graph(RecordedOrder)
register.add_node("bakery", bakery)
register.add_edge(toolkit.START, "bakery")
register.add_edge("bakery", toolkit.END)
checkout = toolkit.System("Recorded bakery order", graph=register, context=rules)

folio = "TYO-0211"
with walletkit.capture(path=business_path) as store:
    offer = checkout.run({"folio": folio, "message": confirmed})

assert offer.ok and offer.data["decision"] == "offer"
assert offer.data["folio"] == folio
print(offer.data["summary"])
print(f"Business Wallet: {business.history().total} recorded execution.")
```

```text
Baguette + 6 mini rolls · 264.60 MXN · 35.40 MXN left
Business Wallet: 1 recorded execution.
```

### 3. One order, two Wallets

Marisol confirms the simulated amount. She also specifies three vanilla minis and three chocolate minis for her receipt, a new detail in this chapter. Read the actual saved offer before creating her receipt. Pass only the fields that belong in her Wallet.

<details>

<summary>See the two capture paths</summary>

```mermaid
flowchart TD
    accTitle: One folio links two different execution records
    S["Real System execution"] --> B[("Business Wallet<br/>Complete recorded workflow")]
    B --> F["Read saved offer<br/>Validate accepted amount"]
    F --> T["Receipt Tool<br/>Project customer fields"]
    T --> P[("Personal Wallet<br/>Accepted receipt")]
    B --> E["Business execution ID"]
    P --> I["Personal execution ID"]
    E --> R["Reconcile using folio"]
    I --> R
    classDef business fill:#dbeafe,stroke:#60a5fa,color:#1e3a8a
    classDef wallet fill:#ede9fe,stroke:#8b5cf6,color:#4c1d95
    classDef result fill:#dcfce7,stroke:#4ade80,color:#14532d
    class S,F,T business
    class B,P wallet
    class E,I,R result
```

</details>

```python
saved_offer = walletkit.open(path=business_path).execution(offer.execution_id)
shop = saved_offer.result().data
assert saved_offer.evidence() == offer.evidence()

@toolkit.tool
def customer_receipt(
    folio: str, count: int, currency: str, total: int, fee: int,
    vanilla: int, chocolate: int, approved_currency: str, approved_total: int,
) -> dict:
    """Record only the accepted amount and selected items."""
    if (currency, total) != (approved_currency, approved_total):
        raise ValueError("Approval does not match the saved offer.")
    if vanilla + chocolate != count:
        raise ValueError("Flavours must match the number of rolls.")
    return {
        "folio": folio, "count": count, "currency": currency,
        "total": total, "fee": fee, "vanilla_minis": vanilla,
        "chocolate_minis": chocolate, "baguette": 1,
    }

receipt_input = {
    "folio": shop["folio"], "count": shop["count"],
    "currency": shop["currency"], "total": shop["total"], "fee": shop["fee"],
    "vanilla": 3, "chocolate": 3,
    "approved_currency": "MXN", "approved_total": 26460,
}
with walletkit.capture(path=personal_path):
    receipt = customer_receipt.run(receipt_input)
assert receipt.ok
print(f"Personal receipt: {receipt.data['vanilla_minis']} vanilla minis, "
      f"{receipt.data['chocolate_minis']} chocolate minis, one baguette.")
print(f"Accepted amount: {receipt.data['total']/100:.2f} MXN.")
print(f"Business: {business.history().total}; personal: {personal.history().total}.")
```

```text
Personal receipt: 3 vanilla minis, 3 chocolate minis, one baguette.
Accepted amount: 264.60 MXN.
Business: 1; personal: 1.
```

### 4. Find the order again

A week later, Marisol returns. The two Wallets contain different execution IDs for the same folio. Give the next System those lookup keys, not the original in-memory answers. An ID is not permission to read its record.

<details>

<summary>See the connections · Find the two stored execution IDs</summary>

```mermaid
flowchart TD
 accTitle: The folio links the order; each record keeps its own execution ID
 F["Folio TYO-0211"]
 B[("Business Wallet")] --> BI["Offer execution ID"]
 P[("Personal Wallet")] --> PI["Receipt execution ID"]
 F -. links .-> BI
 F -. links .-> PI
 BI --> K["Lookup keys"]
 PI --> K
 K --> S["Next System"]
 class B,P wallet
 class F,K evidence
 class S tool
 classDef wallet fill:#ede9fe,stroke:#8b5cf6,color:#4c1d95
 classDef tool fill:#dbeafe,stroke:#60a5fa,color:#1e3a8a
 classDef evidence fill:#dcfce7,stroke:#4ade80,color:#14532d
 classDef fail fill:#fee2e2,stroke:#ef4444,color:#991b1b
```

</details>

```python
lookup = {
    "business": offer.execution_id,
    "personal": receipt.execution_id,
}

assert lookup["business"] != lookup["personal"]
print("Two saved executions linked to folio TYO-0211.")
```

```text
Two saved executions linked to folio TYO-0211.
```

### 5. Build a System that reads Wallet

Marisol asks what she ordered. Instead of asking the bakery to price another basket, give a new System the ability to read existing evidence. Each Tool has one local, deterministic responsibility. This review is allowed to read both stores; the customer-facing response needs only the personal receipt.

```python
@toolkit.tool
def recover_receipt(personal_path: str, personal_id: str) -> dict:
    """Read Marisol's previously accepted receipt."""
    reader = walletkit.open(path=personal_path)
    result = reader.execution(personal_id).result()
    if not result.ok:
        raise ValueError("The saved receipt failed.")
    return {"personal_record": result.data}


@toolkit.tool
def recover_offer(business_path: str, business_id: str) -> dict:
    """Read Ken's original offer and Tool events."""
    reader = walletkit.open(path=business_path)
    result = reader.execution(business_id).result()
    if not result.ok:
        raise ValueError("The saved offer failed.")
    events = [
        event.name
        for run in result.walk()
        for event in run.tool_events
    ]
    return {"business_record": result.data, "business_events": events}
```

Use a separate Tool to compare the records. This checks the original recorded figures and never issues a new quote.

```python
@toolkit.tool
def reconcile_receipts(personal_record: dict, business_record: dict) -> dict:
    """Check identity, quantity and amounts in the two saved records."""
    hers, shop = personal_record, business_record
    base = (shop["yen"] * shop["rate"] + 50) // 100
    fee = (base * shop["fee_percent"] + 50) // 100
    matches = (
        all(hers[key] == shop[key] for key in
            ("folio", "currency", "count", "fee", "total"))
        and hers["vanilla_minis"] + hers["chocolate_minis"] == hers["count"]
        and fee == shop["fee"]
        and base + fee == shop["total"]
        and shop["decision"] == "offer"
    )
    return {"reconciled": matches, "base_cents": base, "fee_cents": fee}
```

**Compose the Tools into two Agents and one System.**

The first Agent reads both Wallets. The second checks their agreement. Both use explicit Graphs; no language model is involved. The System is run outside capture, so reading the original records does not add executions to either Wallet.

<details>

<summary>Explore the receipt review System</summary>

```mermaid
flowchart TD
    accTitle: Receipt review System using saved Wallet evidence
    I["Execution IDs"] --> R1
    PW[("Personal Wallet")] -. saved receipt .-> R1
    BW[("Business Wallet")] -. saved offer .-> R2
    subgraph SYSTEM["Receipt review System"]
      subgraph READ["Reader Agent"]
        R1["recover_receipt · Tool"] --> R2["recover_offer · Tool"]
      end
      subgraph CHECK["Reconciliation Agent"]
        C["reconcile_receipts · Tool"]
      end
      R2 --> C
    end
    C --> O["RunResult · receipt + reconciliation"]
    classDef wallet fill:#ede9fe,stroke:#8b5cf6,color:#4c1d95
    classDef tool fill:#dbeafe,stroke:#60a5fa,color:#1e3a8a
    classDef evidence fill:#dcfce7,stroke:#4ade80,color:#14532d
    class PW,BW wallet
    class R1,R2,C tool
    class O evidence
```

</details>

```python
from pydantic import Field


class ReceiptReview(BaseModel):
    personal_path: str
    personal_id: str
    business_path: str
    business_id: str
    personal_record: dict = Field(default_factory=dict)
    business_record: dict = Field(default_factory=dict)
    business_events: list[str] = Field(default_factory=list)
    reconciled: bool = False
    base_cents: int = 0
    fee_cents: int = 0


recovery = toolkit.Graph(ReceiptReview)
recovery.add_node("recover_receipt", recover_receipt)
recovery.add_node("recover_offer", recover_offer)
recovery.add_edge(toolkit.START, "recover_receipt")
recovery.add_edge("recover_receipt", "recover_offer")
recovery.add_edge("recover_offer", toolkit.END)

check = toolkit.Graph(ReceiptReview)
check.add_node("reconcile_receipts", reconcile_receipts)
check.add_edge(toolkit.START, "reconcile_receipts")
check.add_edge("reconcile_receipts", toolkit.END)

reader_agent = toolkit.Agent("Receipt reader", graph=recovery)
auditor = toolkit.Agent("Receipt reconciliation", graph=check)

review_graph = toolkit.Graph(ReceiptReview)
review_graph.add_node("reader", reader_agent)
review_graph.add_node("auditor", auditor)
review_graph.add_edge(toolkit.START, "reader")
review_graph.add_edge("reader", "auditor")
review_graph.add_edge("auditor", toolkit.END)
receipt_system = toolkit.System("Receipt review", graph=review_graph)
```

**Marisol returns to the bakery.**

Run the new System using only the stored execution IDs and paths. Its response comes from evidence in Wallet, not from the earlier variables or a new prediction.

```python
review_input = {
    "personal_path": str(personal_path),
    "personal_id": lookup["personal"],
    "business_path": str(business_path),
    "business_id": lookup["business"],
}
before_review = (business.history().total, personal.history().total)
review = receipt_system.run(review_input)
assert review.ok and review.data["reconciled"]
assert before_review == (business.history().total, personal.history().total)

hers = review.data["personal_record"]
print(f"Marisol ordered one baguette, {hers['vanilla_minis']} vanilla minis "
      f"and {hers['chocolate_minis']} chocolate minis.")
print(f"Accepted amount: {hers['total']/100:.2f} MXN.")
print("Both Wallets agree; original execution counts unchanged.")
```

```text
Marisol ordered one baguette, 3 vanilla minis and 3 chocolate minis.
Accepted amount: 264.60 MXN.
Both Wallets agree; original execution counts unchanged.
```

### 6. Lineage: why did the price change?

Ken can inspect the Tool events recovered from the original System, and the events of the new review System. The first flowed through pricing; the second only reads and reconciles.

<details>

<summary>See the connections · Compare the two execution paths</summary>

```mermaid
flowchart TD
 accTitle: Original pricing events versus the read-only review
 subgraph ORIGINAL["Original recorded pricing"]
  A["Prepare order"] --> B["Subtotal / convert"]
  B --> C["Downsize"]
  C --> D["Prepare / subtotal / convert"]
  D --> E["Check / verify / explain offer"]
 end
 subgraph REVIEW["New receipt review"]
  R["recover_receipt"] --> S["recover_offer"]
  S --> T["reconcile_receipts"]
 end
 E -. stored Tool events .-> S
 T --> O["No pricing Tool replayed"]
 class A,B,C,D,E,R,S,T tool
 class O evidence
 classDef wallet fill:#ede9fe,stroke:#8b5cf6,color:#4c1d95
 classDef tool fill:#dbeafe,stroke:#60a5fa,color:#1e3a8a
 classDef evidence fill:#dcfce7,stroke:#4ade80,color:#14532d
 classDef fail fill:#fee2e2,stroke:#ef4444,color:#991b1b
```

</details>

```python
business_events = review.data["business_events"]
review_events = [
    event.name
    for run in review.walk()
    for event in run.tool_events
]
assert business_events.count("subtotal") == 2
assert "downsize" in business_events
assert review_events == ["recover_receipt", "recover_offer", "reconcile_receipts"]
print("Original offer: two calculations; smaller rolls selected.")
print("Review: " + ", ".join(review_events) + ".")
print("No pricing Tool executed during the review.")
```

```text
Original offer: two calculations; smaller rolls selected.
Review: recover_receipt, recover_offer, reconcile_receipts.
No pricing Tool executed during the review.
```

### 7. Test the reconciliation

The actual business evidence records a 2,100-yen basket. Its stored conversion terms produce a base of 252.00 MXN and a simulated fee of 12.60 MXN. The review System checks the two amounts. Evaluate the same reconciliation Tool against one matching and one altered receipt.

<details>

<summary>See the connections · Evaluate matching and altered receipts</summary>

```mermaid
flowchart TD
 accTitle: A successful Eval detects a discrepancy instead of approving it
 B[("Saved offer · 264.60 MXN")] --> E["Reconciliation Tool"]
 P["Matching receipt · 264.60 MXN"] --> E
 M["Altered receipt · 264.61 MXN"] --> E
 E --> T["Matching case · true"]
 E --> F["Altered case · false"]
 T --> V["Eval · both expected outcomes pass"]
 F --> V
 class B wallet
 class E tool
 class T,V evidence
 class M,F fail
 classDef wallet fill:#ede9fe,stroke:#8b5cf6,color:#4c1d95
 classDef tool fill:#dbeafe,stroke:#60a5fa,color:#1e3a8a
 classDef evidence fill:#dcfce7,stroke:#4ade80,color:#14532d
 classDef fail fill:#fee2e2,stroke:#ef4444,color:#991b1b
```

</details>

```python
shop = review.data["business_record"]
hers = review.data["personal_record"]
base = review.data["base_cents"]
fee = review.data["fee_cents"]
assert review.data["reconciled"]
print(f"{base/100:.2f} + {fee/100:.2f} = {hers['total']/100:.2f} MXN.")

reconciliation_eval = toolkit.Eval(
    "Receipt reconciliation",
    unit=reconcile_receipts,
    cases=(
        {"input": {"personal_record": hers, "business_record": shop},
         "expected": {"data": {"reconciled": True, "base_cents": 25200, "fee_cents": 1260}}},
        {"input": {"personal_record": {**hers, "total": hers["total"] + 1},
                   "business_record": shop},
         "expected": {"data": {"reconciled": False, "base_cents": 25200, "fee_cents": 1260}}},
    ),
).run()
assert reconciliation_eval.ok
print("Matching receipt: accepted.")
print("Receipt altered by one cent: discrepancy detected.")
```

```text
252.00 + 12.60 = 264.60 MXN.
Matching receipt: accepted.
Receipt altered by one cent: discrepancy detected.
```

### 8. Keep evidence when a run fails

Change the approved amount by one cent. The Tool must reject the attempt, and Wallet should capture that failure without altering the original receipt.

<details>

<summary>See the connections · Preserve the failed and original executions</summary>

```mermaid
flowchart TD
 accTitle: A rejected attempt becomes evidence; the accepted receipt is unchanged
 R["Approval attempt · 264.61 MXN"] --> T["customer_receipt · Tool"]
 T --> F["Rejected RunResult"]
 F --> C["Scoped capture"]
 C --> P[("Personal Wallet")]
 P --> O["Original receipt · 264.60 MXN"]
 P --> X["Failed attempt · retained"]
 O --> U["Original evidence unchanged"]
 class T tool
 class C,P wallet
 class F,X fail
 class O,U evidence
 classDef wallet fill:#ede9fe,stroke:#8b5cf6,color:#4c1d95
 classDef tool fill:#dbeafe,stroke:#60a5fa,color:#1e3a8a
 classDef evidence fill:#dcfce7,stroke:#4ade80,color:#14532d
 classDef fail fill:#fee2e2,stroke:#ef4444,color:#991b1b
```

</details>

```python
with walletkit.capture(path=personal_path):
    rejected = customer_receipt.run({**receipt_input, "approved_total": 26461})
failed = walletkit.open(path=personal_path).execution(rejected.execution_id).result()
original = walletkit.open(path=personal_path).execution(receipt.execution_id)
assert not rejected.ok and not failed.ok
assert original.evidence() == receipt.evidence()
assert personal.history().total == 2 and business.history().total == 1
print("Attempted approval: 264.61 MXN. Expected rejection; observed rejection: PASS.")
print("Original 264.60 MXN receipt unchanged: PASS.")
print(f"Personal Wallet now contains {personal.history().total} executions, including the failure.")
```

```text
Attempted approval: 264.61 MXN. Expected rejection; observed rejection: PASS.
Original 264.60 MXN receipt unchanged: PASS.
Personal Wallet now contains 2 executions, including the failure.
```

### 9. Usage: reading does not run the model

This tutorial used Python, so no model requests were needed. Check that reading a saved result changes neither execution history nor recorded usage.

<details>

<summary>See the connections · Measure reading without inference</summary>

```mermaid
flowchart TD
 accTitle: History and observed usage are identical before and after reading
 B[("Business · 1 execution")] --> S["Before: history + usage"]
 P[("Personal · 2 executions")] --> S
 S --> R["Open / execution / result"]
 R --> A["After: history + usage"]
 A --> V["Counts unchanged · 0 model requests"]
 class B,P wallet
 class R tool
 class S,A,V evidence
 classDef wallet fill:#ede9fe,stroke:#8b5cf6,color:#4c1d95
 classDef tool fill:#dbeafe,stroke:#60a5fa,color:#1e3a8a
 classDef evidence fill:#dcfce7,stroke:#4ade80,color:#14532d
 classDef fail fill:#fee2e2,stroke:#ef4444,color:#991b1b
```

</details>

```python
for role, location in (("Business", business_path), ("Personal", personal_path)):
    reader = walletkit.open(path=location)
    usage = reader.usage().to_dict()
    before = reader.history().total
    key = lookup[role.lower()]
    reader.execution(key).result()
    assert reader.history().total == before
    assert reader.usage().to_dict() == usage
    assert usage["model_requests"] == 0
    label = "execution" if before == 1 else "executions"
    print(f"{role}: {before} {label}; {usage['model_requests']} model requests.")
print("Reading both histories left their usage unchanged: PASS.")
```

```text
Business: 1 execution; 0 model requests.
Personal: 2 executions; 0 model requests.
Reading both histories left their usage unchanged: PASS.
```

### 10. Persistent budgets

Ken sets aside an allowance for two future model requests. This example does not bind a provider or consume the allowance. Reading the receipt costs no model request. Reopen the same named budget to check its remaining capacity.

<details>

<summary>See the connections · Read the persistent request allowance</summary>

```mermaid
flowchart TD
 accTitle: Retrieval does not consume the future inference budget
 W[("Business Wallet")] --> B["Budget · 2 remaining"]
 B --> R["Read saved offer"]
 R --> N["Reopen next-saturday budget"]
 N --> O["2 remaining · no reservation"]
 class W,B wallet
 class R tool
 class O evidence
 classDef wallet fill:#ede9fe,stroke:#8b5cf6,color:#4c1d95
 classDef tool fill:#dbeafe,stroke:#60a5fa,color:#1e3a8a
 classDef evidence fill:#dcfce7,stroke:#4ade80,color:#14532d
 classDef fail fill:#fee2e2,stroke:#ef4444,color:#991b1b
```

</details>

```python
with walletkit.capture(path=business_path) as store:
    budget = store.budget(name="next-saturday", limit=2)
    before = budget.remaining()
    store.execution(offer.execution_id).result()
    after = budget.remaining()

with walletkit.capture(path=business_path) as store:
    reopened_budget = store.budget(name="next-saturday", limit=2)
    remaining = reopened_budget.remaining()

assert before == after == remaining == 2
print(f"Budget: {before} requests before reading; {after} after reading.")
print(f"Reopened budget: {remaining} requests remaining.")
```

```text
Budget: 2 requests before reading; 2 after reading.
Reopened budget: 2 requests remaining.
```

### 11. Putting it all together

Ken knows why the regular basket exceeded the budget. Marisol remembers the amount and flavours. The altered approval was rejected and retained as evidence. A second System used the saved evidence through three deterministic Tools. Its reading did not replay any pricing operation or change either history. The allowance for future requests is unchanged.

<details>

<summary>See the complete journey</summary>

```mermaid
flowchart LR
    accTitle: Capture, recover, reconcile and protect a future run
    A[Capture System] --> B[Recover evidence]
    B --> C[Reconcile receipts]
    C --> D[Inspect failure]
    D --> E[Check usage]
    E --> F[Read remaining budget]
    classDef status fill:#dcfce7,stroke:#4ade80,color:#14532d
    class C,D,E,F status
```

</details>

## Integrations

The core walkthrough ran locally with zero model requests. These optional snippets are not part of Run All.

### Readable reports

After capturing an order, use the same read API to inspect it. These optional views read the existing records, not additional executions.

```python
reader = walletkit.open(path=business_path)
reader.history(limit=5).show()
execution = reader.execution(offer.execution_id)
execution.show(view="activity")
reader.usage(group_by="name").show()
```

### Two capture patterns

| Capture | Use |
| --- | --- |
| Process-wide activation | `wallet = walletkit.activate(path="./shop")`; call `wallet.deactivate()` afterward. |
| Scoped capture | `with walletkit.capture(path="./shop") as wallet:` to route one block. |

### Guard real inference

Choose the provider, endpoint and request allowance before running a live actor. For a matching configured provider:

<details>

<summary>See the connections · Connect a request budget to live inference</summary>

```mermaid
flowchart TD
 accTitle: Optional integration: protect supported provider requests before execution
 W[("Wallet")] --> B["Budget · 5 requests"]
 B --> G["Guard actor run"]
 G --> C["Reserve before supported transport attempt"]
 C --> O["Model response or failure"]
 class W,B,G wallet
 class C tool
 class O evidence
 classDef wallet fill:#ede9fe,stroke:#8b5cf6,color:#4c1d95
 classDef tool fill:#dbeafe,stroke:#60a5fa,color:#1e3a8a
 classDef evidence fill:#dcfce7,stroke:#4ade80,color:#14532d
 classDef fail fill:#fee2e2,stroke:#ef4444,color:#991b1b
```

</details>

```python
def run_with_limit(wallet, actor, prompt):
    limit = wallet.budget(name="morning-shift", limit=5)
    with limit:
        return actor.run(prompt)
```

The budget is a count of requests, not an invoice or monetary limit. The guard covers supported transport paths across the process, including worker threads. Consult the [provider and transport rules](https://github.com/JacoboGGLeon/agentic_wallet/blob/main/PORTABILITY.md) before using custom endpoints or Bedrock. Keep protection in place if a worker may outlive the caller timeout.

### Capture and recover on S3

The same capture and read API accepts an authorized S3 prefix and storage session. The following code is a configuration example; it was not run against AWS.

```python
def save_order(system, order, prefix, storage_session):
    with walletkit.capture(s3=prefix, session=storage_session) as wallet:
        result = system.run(order)
        assert wallet.execution(result.execution_id).evidence() == result.evidence()
        return result.execution_id

def read_order(prefix, storage_session, execution_id):
    reader = walletkit.open(s3=prefix, session=storage_session)
    return reader.execution(execution_id).evidence()
```

Use the same approved storage identity and scope to reopen a record. Inference and storage credentials are separate. An execution ID is not permission to read a record. Wallet does not automatically redact or sign records.

## Wallet Monitor

Install the optional monitor extra and open the actual stores from this walkthrough. Start explicitly and stop when finished:

```python
left = walletkit.open(path=personal_path).monitor(port=8767)
right = walletkit.open(path=business_path).monitor(port=8768)
left.show()
right.show()
# When finished:
left.stop()
right.stop()
```

The monitor is not started in the main walkthrough.

## Tutorials and documentation

- [Agentic Systems chapter I](https://github.com/JacoboGGLeon/agentic_systems/blob/main/README.md#from-zero-to-hero)
- [Wallet API and CLI](https://github.com/JacoboGGLeon/agentic_wallet/blob/main/API.md)
- [Storage, identity and budgets](https://github.com/JacoboGGLeon/agentic_wallet/blob/main/PORTABILITY.md)
- [Additional examples](https://github.com/JacoboGGLeon/agentic_wallet/blob/main/examples/Two_Wallets.ipynb)

### Install the Agentic Wallet Skill

[Download the ChatGPT or Codex Skill](https://raw.githubusercontent.com/JacoboGGLeon/agentic_wallet/main/downloads/agentic-wallet-skill-1.5.0.zip). This teaches an assistant how to use Wallet; install the Python SDK separately.

## CLI and diagnostics

```bash
agentic-wallet doctor
agentic-systems doctor --text
```

Wallet Doctor resolves storage identity without activating capture. S3 diagnostics may contact AWS. Check an approved environment before use.

## Quality gate

[Notebook source](https://github.com/JacoboGGLeon/agentic_wallet/blob/main/docs/tokyo/Agentic_Wallet_Tokyo_Illustrated.ipynb) · [Executed evidence](https://github.com/JacoboGGLeon/agentic_wallet/blob/main/docs/tokyo/Agentic_Wallet_Tokyo_Illustrated.executed.ipynb) · [Verification notes](https://github.com/JacoboGGLeon/agentic_wallet/blob/main/docs/tokyo/Agentic_Wallet_Tokyo_Illustrated.verification.md)

This offline walkthrough uses the matching Systems 2.2.0 + Wallet 1.5.0 wheels and synthetic data. The independent verification cell in the executed notebook checks the original evidence and remaining budget from a fresh Python process; the main example never needs subprocess or hashing. No model or AWS inference is requested. The [CI runs](https://github.com/JacoboGGLeon/agentic_wallet/actions/workflows/ci.yml) and [testing guide](https://github.com/JacoboGGLeon/agentic_wallet/blob/main/TESTING.md) cover other checks; confirm real AWS access separately.

## Design principles

- Capture explicitly and retain failures alongside successful decisions.
- Keep only the fields needed for the intended audience.
- Read evidence without repeating the workload.
- Keep request budgets, storage access and inference credentials separate.

## Contact

[Report a reproducible issue](https://github.com/JacoboGGLeon/agentic_wallet/issues) · [Project repository](https://github.com/JacoboGGLeon/agentic_wallet) · [Author](https://www.linkedin.com/in/jacoboggleon/)
