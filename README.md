<p align="center"><img src="https://raw.githubusercontent.com/JacoboGGLeon/agentic_wallet/main/Agentic_Systems_Wallet_1.4.2/library/agentic_wallet/assets/agentic-systems-wallet.png" alt="Agentic Wallet" width="320"></p>

# Agentic Wallet

**Your agent runs should outlive your notebook kernel.**

Agentic Wallet keeps the inputs, results, errors and execution evidence from Agentic Systems in local files or S3. Come back from another kernel, find a run by its ID, and inspect what actually happened. Add a persistent request budget before making model calls, so retries and failed attempts count too.

[Public API](https://github.com/JacoboGGLeon/agentic_wallet/blob/main/API.md) · [Storage and request budgets](https://github.com/JacoboGGLeon/agentic_wallet/blob/main/PORTABILITY.md)

Wallet **1.5.0** targets Systems **2.2.0** on Python 3.11+. The adapter also supports 2.1.10 and 2.1.11. Use local storage without AWS credentials or connect to S3 through an authorized session. Inference credentials are independent of storage.

## Install the candidate

Place both verified wheels in the current directory. These instructions work before publication.

```bash
python -m pip install ./agentic_systems-2.2.0-py3-none-any.whl "./agentic_wallet-1.5.0-py3-none-any.whl[monitor]"
```

Omit `[monitor]` if you only need the Python API. In Jupyter, use `%pip` in the intended kernel and restart it after upgrading.

## Check the installation

Run both diagnostics in the environment that contains the wheels. For a local
first run, use a clean configuration without an S3 override. The configure
command saves a new default destination in your user configuration. Set
`AGENTIC_WALLET_CONFIG` to a separate file before trying this if you already
have a destination.

```bash
python -m pip check
agentic-systems doctor --text
agentic-wallet configure --path ./my-wallet --timezone UTC
agentic-wallet doctor
```

Systems reports provider configuration offline by default. Wallet resolves
the storage identity and prints JSON without enabling capture. An S3 destination
may require AWS identity calls. Neither default diagnostic requests inference.
The legacy JSON key `Destino S3` also holds local file URIs. See the
[CLI reference](https://github.com/JacoboGGLeon/agentic_wallet/blob/main/API.md#cli).

## Capture a real workflow

This example runs entirely in Python. It defines a Tool, puts it in a System, and captures the result without calling a model or AWS.

```python
from pydantic import BaseModel
import agentic_systems as toolkit
import agentic_wallet

class Order(BaseModel):
    quantity: int
    unit_price_cents: int
    total_cents: int = 0

@toolkit.tool
def price_order(quantity: int, unit_price_cents: int) -> dict:
    """Price an order using integer cents."""
    if quantity <= 0 or unit_price_cents < 0:
        raise ValueError("Positive quantity and nonnegative price required")
    return {"total_cents": quantity * unit_price_cents}

graph = toolkit.Graph(Order)
graph.add_node("price", price_order)
graph.add_edge(toolkit.START, "price")
graph.add_edge("price", toolkit.END)
system = toolkit.System("order_pricing", graph=graph)

with agentic_wallet.capture(path="./my-wallet") as wallet:
    result = system.run({"quantity": 3, "unit_price_cents": 250})
    assert result.ok and result.data["total_cents"] == 750
    print(result.execution_id)

    failed = system.run({"quantity": 0, "unit_price_cents": 250})
    assert not failed.ok  # The rejected order is part of the history too.

wallet.history().show()
wallet.usage().show()
assert wallet.execution(failed.execution_id).evidence() == failed.evidence()
```

Capture includes Agent, System, Environment and Eval runs, including direct compiled executions and nested participants. History counts unique roots; nested work remains available in the evidence.

## Open the same run from another kernel

Copy the printed execution ID. In a fresh kernel or Python process, use the same absolute storage location and OS identity:

```python
import agentic_wallet

reader = agentic_wallet.open(path="/absolute/path/to/my-wallet")
saved = reader.execution("PASTE_THE_PRINTED_EXECUTION_ID")
evidence = saved.evidence()
saved.show()
```

`open()` reads existing records without enabling capture. Reading evidence does not replay the System or make model calls. This recovers recorded results; resuming a live graph after a process restart is a separate concern.

For S3, replace `path=` in both kernels with your own authorized destination:

```python
import os
import boto3
import agentic_wallet

storage_session = boto3.Session()
reader = agentic_wallet.open(
    s3=os.environ["AGENTIC_WALLET_S3"], session=storage_session,
)
reader.history().show()
```

Use the same `s3=` and `session=` arguments with `capture()` to record there. Wallet resolves the storage scope from your AWS identity and Studio metadata. Personal Spaces do not need an employee identifier. IAM permissions still govern who can read and write the prefix.

## Put a persistent limit around model calls

A budget counts **request attempts**, including failures and SDK retries. It is not a dollar estimate. Reopening the same budget with the same name, limit and storage scope preserves its reservations; restarting the kernel does not replenish it.

Use `budget.protect(provider="vllm-runtime", endpoint=base_url)` with the same OpenAI-compatible URL as your runtime (default `http://127.0.0.1:8000/v1`). The guard covers supported HTTPX and botocore calls in the current process. Direct HTTP calls such as Doctor probes are outside its scope. Keep separate budget names for each endpoint.

The example below makes a real Ollama call when you run it. Start your local Ollama server, set `OLLAMA_MODEL` to a model you have pulled, and choose the request limit before executing. It reuses the `price_order` Tool defined above.

Ollama uses the optional OpenAI-compatible client. Install it first:

```bash
python -m pip install "./agentic_systems-2.2.0-py3-none-any.whl[openai]"
```

```python
import os

endpoint = "http://127.0.0.1:11434/v1"
runtime = toolkit.runtime(
    provider="ollama-runtime", model=os.environ["OLLAMA_MODEL"],
    endpoint=endpoint, max_turns=1, max_tool_calls=1,
    max_tokens=256, max_retries=0,
)
actor = toolkit.Agent(
    "order_assistant", runtime=runtime,
    framework=toolkit.framework("native"),
    skills=(toolkit.skill(name="pricing", tools=(price_order,)),),
    instructions="Use price_order for the requested quantity and price in cents.",
)

with agentic_wallet.capture(path="./my-wallet") as wallet:
    budget = wallet.budget(name="local-pricing-v1", limit=10)
    with budget.protect(provider="ollama-runtime", endpoint=endpoint):
        answer = actor.run("Price 3 items at 250 cents each.")
    budget.status().show()
```

The same guard supports `bedrock-runtime` with IAM or an API key, and `openai-runtime` with an API key. Configure the actor's runtime and credentials separately. Keep the guard open until workers finish; a caller timeout does not kill a worker. See [provider and storage recipes](https://github.com/JacoboGGLeon/agentic_wallet/blob/main/PORTABILITY.md) and the [budget contract](https://github.com/JacoboGGLeon/agentic_wallet/blob/main/API.md).

## Inspect runs in the monitor

The optional monitor is a read-only Streamlit dashboard for history, usage and execution details. It uses the same wallet records and does not perform inference.

Run `agentic-wallet monitor --port 8767` for the configured destination and
stop it with Ctrl+C. Alternatively, use the open reader in your notebook.

```python
monitor = reader.monitor()  # Open the returned link in Jupyter or Studio.
# When finished:
monitor.stop()
```

The packaged original logo is also included in the authoring skill ZIP. The monitor and the Python API are part of the same distribution.

## Build with ChatGPT or Codex

Copy the complete `skills/agentic-wallet` directory from the Wallet 1.5.0 checkout into a project’s `.agents/skills/`. Installing the Python package alone does not install the assistant skill.

Pair it with the Systems 2.2.0 skill. Ask the assistant to build an order workflow, capture it locally and verify readback from a fresh kernel.

## Previous release validation

The published **Wallet 1.4.1 + Systems 2.1.11** pair passed the focused user-run ADA
validation with Bedrock IAM, real S3 capture and an existing persistent budget.
Another kernel verified **22 new executions and 26 historical failed/incomplete
anchors**, with the history and counters unchanged. The parent moved **20 → 24/40**
and the release sublimit used **4/4**; both older diagnostic caps stayed **2/2**.
Readback made zero model calls and zero S3 writes.

Local Ollama, OpenAI API key and personal-Space IAM also passed the focused
Tool/judge and recovery matrix. With a refreshed Bedrock API key, authentication,
capture and recovery passed; its full Tool/judge matrix was not repeated.
Enterprise monitor browser/proxy access remains separate. Read the [ADA record and
remaining scope](https://github.com/JacoboGGLeon/agentic_wallet/blob/main/VALIDATION_ADA_2026-12-17.md).

## What this release changes

Wallet 1.5.0 adds Systems 2.2.0 and support for vLLM request budgets. Storage scopes, existing evidence and budget names remain compatible.

Earlier candidate checks retained a positive judge response that failed strict parsing because it used Markdown fences. That execution remains failed. The later published-wheel ADA run passed the focused checks below; the [validation record](https://github.com/JacoboGGLeon/agentic_wallet/blob/main/VALIDATION_ADA_2026-12-17.md) preserves both outcomes.

Evidence may include business inputs and model outputs. Choose storage with appropriate access controls. Wallet does not automatically redact or sign records. The original directory name `Agentic_Systems_Wallet_1.4.2` is independent of the Python package version.
