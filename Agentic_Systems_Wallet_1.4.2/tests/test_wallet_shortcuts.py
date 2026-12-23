"""Offline acceptance of the budget context, snapshot recovery and destinations."""
import asyncio
import json
from concurrent.futures import ThreadPoolExecutor

import httpx
import pytest
import agentic_systems as toolkit
import agentic_wallet as walletkit
from agentic_wallet import _api


@pytest.fixture
def destination(monkeypatch, tmp_path):
    monkeypatch.delenv("AGENTIC_WALLET_S3", raising=False)
    monkeypatch.delenv("AGENTIC_WALLET_PATH", raising=False)
    monkeypatch.setenv("AGENTIC_WALLET_CONFIG", str(tmp_path / "settings.json"))
    monkeypatch.setattr(_api.sysconfig, "get_path", lambda *args, **kw: str(tmp_path))
    return tmp_path / "local"


def test_destination_precedence(destination, monkeypatch):
    with pytest.raises(walletkit.ConfigurationError):
        walletkit.open()
    assert not destination.exists()
    config = walletkit.configure(path=destination)
    settings = json.loads(config.read_text())
    assert settings["path"] == str(destination.resolve())
    assert walletkit.open().location == walletkit.open(path=destination).location
    monkeypatch.setenv("AGENTIC_WALLET_PATH", str(destination.parent / "other"))
    assert walletkit.open().location != walletkit.open(path=destination).location
    walletkit.configure(s3="s3://example-data/records/")
    assert _api._settings()[0] == "s3://example-data/records/"
    monkeypatch.setenv("AGENTIC_WALLET_S3", "s3://example-data/override/")
    assert _api._settings()[0] == "s3://example-data/override/"
    monkeypatch.setenv("AGENTIC_WALLET_S3", "")
    with pytest.raises(walletkit.ConfigurationError):
        walletkit.open()
    assert _api._settings(path=destination)[0] == destination.resolve()
    before = config.read_bytes()
    for bad in ("", "   ", "s3://wrong/place"):
        with pytest.raises(walletkit.ConfigurationError):
            walletkit.configure(path=bad)
        with pytest.raises(walletkit.ConfigurationError):
            walletkit.Wallet(path=bad)
    assert config.read_bytes() == before


@pytest.mark.parametrize("url", [
    "https://api.openai.com/v1/responses",
    "http://127.0.0.1:11434/api/chat",
    "http://127.0.0.1:8000/v1/chat/completions",
    "https://bedrock-runtime.us-east-2.amazonaws.com/model/demo/converse",
])
def test_default_budget(destination, url):
    sent = []
    def respond(request):
        sent.append(request.method)
        return httpx.Response(503 if len(sent) == 1 else 200)
    wallet = walletkit.Wallet(path=destination)
    budget = wallet.budget(name="demo", limit=2)
    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        with budget as active, budget:
            assert active is budget
            assert client.post(url).status_code == 503
            with ThreadPoolExecutor(1) as pool:
                assert pool.submit(client.post, url).result().status_code == 200
            with pytest.raises(walletkit.BudgetExceeded):
                client.post(url)
            with pytest.raises(walletkit.ConfigurationError):
                client.post("https://uncovered.invalid/v1/responses")
        assert sent == ["POST", "POST"]
        assert client.post(url).status_code == 200
    reopened = walletkit.Wallet(path=destination).budget(name="demo", limit=2)
    assert reopened.remaining() == 0 and reopened.used() == 2


def test_custom_route_and_overlap(destination):
    wallet = walletkit.Wallet(path=destination)
    one = wallet.budget(name="one", limit=1)
    two = wallet.budget(name="two", limit=1)
    endpoint = "https://custom.invalid/v1"

    async def exercise():
        transport = httpx.MockTransport(lambda req: httpx.Response(200))
        async with httpx.AsyncClient(transport=transport) as client:
            with one:
                with pytest.raises(walletkit.ConfigurationError):
                    with two:
                        pytest.fail("conflicting budgets")
                with one.protect(provider="vllm-runtime", endpoint=endpoint):
                    await client.post(endpoint + "/chat/completions")
                    with pytest.raises(walletkit.ConfigurationError):
                        await client.post(endpoint + "/unknown")
                assert (await client.get(endpoint + "/models")).status_code == 200
    asyncio.run(exercise())
    assert one.used() == 1 and two.used() == 0


def test_latest_and_result(destination):
    calls = []

    @toolkit.tool
    def double(value: int) -> dict:
        calls.append(value)
        if value < 0:
            raise ValueError("negative")
        return {"value": value * 2}

    with walletkit.capture(path=destination) as wallet:
        assert wallet.latest() is None
        good = double.run({"value": 4})
        bad = double.run({"value": -1})
    reader = walletkit.open(path=destination)
    assert reader.latest(name="missing") is None
    assert reader.latest().id == reader.history()[0].id
    for original in (good, bad):
        execution = reader.execution(original.execution_id)
        recovered = execution.result()
        assert recovered.evidence() == original.evidence()
        assert reader.latest(name="double", status=execution.status).id == original.execution_id
        recovered.data["mutated"] = True
        assert execution.evidence() == original.evidence()
    for snapshot in ({}, {"legacy": True}, {"data": {"value": 8}}):
        record = walletkit.Execution(None, {"evidence": snapshot})
        with pytest.raises(walletkit.CaptureError):
            record.result()
        assert record.evidence() == snapshot
    assert calls == [4, -1]
