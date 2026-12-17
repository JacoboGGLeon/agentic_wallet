<p align="center"><img src="https://raw.githubusercontent.com/JacoboGGLeon/agentic_wallet/main/Agentic_Systems_Wallet_1.4.2/library/agentic_wallet/assets/agentic-systems-wallet.png" alt="Agentic Wallet" width="320"></p>

# agentic_wallet

Native Agentic Systems 2.1.11 wallet. Version 1.4.1 supports S3 or local files,
ADA, personal SageMaker Studio and local execution. It does not require an
employee identifier. S3 identity and inference credentials are independent.

```python
import agentic_wallet

wallet = agentic_wallet.activate(path="./my-wallet")
# Alternatively: activate(s3="s3://bucket/prefix/", session=storage_session)
budget = wallet.budget(name="experiment-v1", limit=10)
with budget.protect(provider="openai-runtime"):
    result = actor.run("My request")
wallet.deactivate()
```

`protect` also supports `ollama-runtime` (declare its endpoint) and
`bedrock-runtime` (IAM or API key). It guards matching inference traffic across
the current process, so keep the context open until workers finish. The same
persistent budget can protect multiple providers. It counts attempts, not money.
Local files need no AWS credentials; S3 still requires its own AWS access.
Historical ADA paths and the 1.3 session budget API remain compatible.

## Unified budget API (1.3.0)

```python
session = boto3.Session(region_name="us-east-1")
budget = wallet.budget(name="my-existing-budget", limit=30, session=session,
                       spec={"model": "amazon.nova-pro-v1:0"})
budget.status()
budget.check_available()
```

Configure the budget before creating clients or actors from that session.
Each Bedrock transport attempt (including retries/failures) reserves once in S3.
Repeated compatible configuration returns the same handle; it does not reset
the limit or add a second hook. Another budget/wallet cannot silently replace
the session's binding. Detach explicitly with `wallet.detach_budget(session=session)`.
Detaching never deletes reservations; capture deactivation does not detach budgets.
`budget.remaining()` and `budget.status()` are read-only snapshots. Preflight is
not a capacity reservation; concurrent work may still exhaust the budget later.
Read-only wallets reject budget creation. The previous RequestBudget import
remains compatible, but examples use the Wallet object as their entry point.

The public grammar is documented in API.md in the source repository.

Version 1.2.2 fixes budget scope validation, asynchronous recording I/O,
chronological ordering across timezones and preservation of falsy JSON outputs.

Install from PyPI after release:

```bash
python -m pip install 'agentic-wallet[monitor]==1.3.0'
```

In an ADA notebook use `%pip install 'agentic-wallet[monitor]==1.3.0'` and restart
the kernel. ADA must be able to reach its authorized package index and provide
STS/S3 permissions and Studio metadata. Installation does not grant permissions.

Async cancellation waits for an already admitted storage operation off-loop.
Cancellation during start prevents business work and records a cancelled close;
cancellation during result persistence preserves that result without a second
terminal write. Worker threads themselves cannot be cancelled.

RequestBudget validates the scope when passed a Wallet. Passing S3Store directly
is a low-level interface whose caller owns scope validation.

```python
import agentic_wallet

# Once, unless ADA already supplies AGENTIC_WALLET_S3 or a configuration file:
agentic_wallet.configure(s3="s3://your-bucket/your-prefix/")

wallet = agentic_wallet.activate()
result = system.run(input_data)
wallet.history()
wallet.execution(result.execution_id)
wallet.usage(run_id=result.execution_id)
```

In notebooks reports render automatically with Rich. In scripts call `.show()`; `.to_dict()` and `.to_json()` export the same snapshot without another query. `agentic_wallet.open()` reads without enabling capture. `with agentic_wallet.capture() as wallet:` scopes capture to roots started in that context. Process capture starts explicitly at `activate()`; it is not enabled merely by importing or installing the package. Use `wallet.deactivate()` to stop admitting new roots while retaining in-flight recording and queries.

An explicit S3 argument, AGENTIC_WALLET_S3, or a configuration file is required. Configuration stores destination/timezone only. It never stores credentials or identity. Configure through `agentic-wallet configure --s3 s3://...` or `agentic_wallet.configure(...)`. `AGENTIC_WALLET_CONFIG` selects a different configuration file.

The wire format remains compatible with the previous ada_wallet: `agentic.started`, `agentic.result`, `agentic.exception`, and `wallet.*` budget records. Existing S3 paths are not renamed, copied or deleted. The new distribution has no dependency on ada_wallet. An active old capture adapter is rejected to prevent duplicate instrumentation; deactivate/remove the old startup configuration and restart before switching.

Scope is resolved from STS and Studio metadata; shared Spaces without an attributable person are rejected. Read/write handles are bound to that resolved identity and reject identity/Space changes. Prefix separation does not replace AWS IAM authorization.

History defaults to unique roots, newest first, including failures and starts without a close (`incomplete`). Filters use exact owner names, statuses and half-open time ranges. Naive dates use the configured timezone. Pagination uses a stable in-memory snapshot. This first version lists/reads the relevant S3 record prefixes on each new query; it does not yet provide a server-side historical index. Reports never requery on display/export.

Usage sums root metrics once; `model_requests` means `inference_requests`, not generic SDK `requests`. Unknown metrics remain None. SDK requests can include local Tools. Transport reservations are historical, not a bill and not attributable to individual runs without linkage. Explicit usage selections reject nested/non-root IDs and unknown IDs rather than silently returning zero. Output text is not evidence that a Tool executed; inspect stored Tool events.

All retained inputs, outputs and provider evidence are visible to the AWS identities authorized to read their S3 prefix. This version preserves SDK evidence and does not add an automatic redaction policy. No cryptographic signing, blockchain, immutable storage guarantee, live streaming or durable graph recovery is claimed.

## Read-only dashboard (1.1)

Install the same distribution with its `[monitor]` extra. `monitor = wallet.monitor()` starts the packaged Streamlit application on loopback and exposes an HTML link through Studio/Jupyter's proxy. `monitor.stop()` closes only that owned service. The dashboard uses the existing wallet queries, has no chat/agents and performs no inference or wallet writes. It verifies that its default AWS session resolves to the launching wallet's scope.

`execution.activity()` returns a pure snapshot projection for participants, messages, Tool events, Skill and graph declarations. The original evidence remains unchanged.

## Identidad visual

El logotipo de Agentic Systems Wallet proporcionado por el usuario se incluye como PNG original, conservando su transparencia, en `agentic_wallet/assets/agentic-systems-wallet.png`. El monitor lo usa en la barra lateral y como icono. El notebook de ejecuciÃ³n no incluye el logo. El nombre del mÃ³dulo Python sigue siendo `agentic_wallet`.

La revisiÃ³n visual 1.4.1 organiza el monitor en Resumen, HistÃ³rico y Consumo. El detalle ofrece Resultado, Actividad y Datos originales. Los estados se presentan en espaÃ±ol; los cÃ³digos originales y los datos guardados no cambian. La bÃºsqueda del dashboard admite coincidencias parciales y espacios en lugar de guiones bajos; el filtro `name` de la API Python conserva su coincidencia exacta.
