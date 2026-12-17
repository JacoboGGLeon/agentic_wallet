# Agentic Wallet

<p align="center"><img src="Agentic_Systems_Wallet_1.4.2/library/agentic_wallet/assets/agentic-systems-wallet.png" alt="Agentic Wallet" width="320"></p>

Portable capture, history and persistent request budgets for Agentic Systems 2.1.11.
Version: **1.4.1**. Python 3.11+. S3 in ADA/SageMaker/local AWS sessions,
or local files without AWS credentials. Inference identity is separate from storage.

```python
import agentic_wallet
wallet = agentic_wallet.activate(path="./my-wallet")
# Or: activate(s3="s3://your-bucket/prefix/", session=storage_session)
budget = wallet.budget(name="experiment-v1", limit=10)
with budget.protect(provider="ollama-runtime", endpoint="http://127.0.0.1:11434/v1"):
    result = actor.run(input_data)
wallet.deactivate()
```

The actor/runtime is configured separately. Guards support Bedrock IAM/API key,
OpenAI and Ollama. Failed attempts and SDK retries consume reservations.
The limit counts requests, not dollars. Keep guards active until workers finish.

Install the version-pinned package, or use the hash-verified supplied wheel during release validation:
`python -m pip install 'agentic-wallet[monitor]==1.4.1'`.

The [Codex/ChatGPT skill](skills/agentic-wallet/SKILL.md), including its logo,
is distributed separately; pip does not install it in the assistant's skill directory.
See [portability](PORTABILITY.md), [API](API.md), [testing](TESTING.md) and [release status](RELEASING.md).

The original bundle directory name 1.4.2 is historical, not the distribution version.
Corporate ADA access and the complete Agentic Systems grammar suite remain separate
validation milestones; do not infer them from the package unit tests.
