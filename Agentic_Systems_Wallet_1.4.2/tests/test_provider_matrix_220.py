"""No live credentials or model requests. S3 uses the test transport."""
import asyncio
import httpx
import pytest
import test_native_api as fixture

aw = fixture.aw


@pytest.mark.parametrize("backend", ["local", "s3-simulated"])
@pytest.mark.parametrize("provider,endpoint,path", [
    ("openai-runtime", "https://api.openai.com/v1", "/responses"),
    ("bedrock-runtime", "https://bedrock-runtime.us-east-2.amazonaws.com", "/model/qwen/converse"),
    ("ollama-runtime", "http://127.0.0.1:11434/v1", "/chat/completions"),
    ("ollama-runtime", "https://ollama.com", "/api/chat"),
    ("vllm-runtime", "https://example.invalid/cluster/v1", "/chat/completions"),
])
def test_budget_matrix(tmp_path, backend, provider, endpoint, path):
    location = (dict(path=tmp_path) if backend == "local"
                else dict(s3=f"s3://offline-wallet-tests/matrix/{tmp_path.name}/"))
    requests = []

    def reply(req):
        requests.append(req.method)
        return httpx.Response(503 if req.method == "POST" and requests.count("POST") == 1 else 200)

    async def exercise():
        async with httpx.AsyncClient(transport=httpx.MockTransport(reply)) as client:
            await client.get(endpoint + "/models")
            assert (await client.post(endpoint + path)).status_code == 503
            assert (await client.post(endpoint + path)).status_code == 200
            with pytest.raises(aw.BudgetExceeded):
                await client.post(endpoint + path)

    with aw.capture(**location) as wallet:
        budget = wallet.budget(name="matrix", limit=2)
        with budget.protect(provider=provider, endpoint=endpoint):
            asyncio.run(exercise())
        assert requests == ["GET", "POST", "POST"]
        assert budget.used() == 2
    with aw.capture(**location) as reopened:
        restored = reopened.budget(name="matrix", limit=2)
        assert restored.used() == 2
        with restored.protect(provider=provider, endpoint=endpoint), pytest.raises(aw.BudgetExceeded):
            with httpx.Client(transport=httpx.MockTransport(reply)) as client:
                client.post(endpoint + path)
        assert requests == ["GET", "POST", "POST"]
