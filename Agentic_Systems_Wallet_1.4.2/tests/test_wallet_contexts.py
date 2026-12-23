"""Direct Tool evidence and independent capture contexts on the installed SDK."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Event

import pytest
import agentic_systems as toolkit
import agentic_wallet as walletkit
from agentic_wallet import _api


@toolkit.tool
def plus(value: int) -> dict:
    if value < 0:
        raise ValueError("negative input")
    return {"value": value + 1}


@pytest.fixture(autouse=True)
def clean_process(monkeypatch, tmp_path):
    monkeypatch.setattr(_api, "_PROCESS", None)
    monkeypatch.setenv("AGENTIC_WALLET_CONFIG", str(tmp_path / "config.json"))


def verify(wallet, *results):
    assert wallet.history().total == len(results)
    assert wallet.usage().to_dict()["execution_count"] == len(results)
    for result in results:
        assert wallet.execution(result.execution_id).evidence() == result.evidence()


def test_direct_and_nested_tools(tmp_path):
    @toolkit.tool
    def twice(value: int) -> dict:
        """Invoke the public Tool facade inside another captured call."""
        child = plus.run({"value": value})
        return plus.run(child.data).data

    with walletkit.capture(path=str(tmp_path)) as wallet:
        direct = plus.run({"value": 1})
        failed = plus.run({"value": -1})
        async_result = asyncio.run(plus.arun({"value": 3}))
        assert direct.ok and async_result.ok and not failed.ok
        actor = toolkit.Agent("counter", runtime=toolkit.runtime(provider="python-runtime"),
                              skills=(toolkit.skill(name="math", tools=(plus,)),))
        agent = actor.run({"value": 1})
        report = toolkit.Eval("test", unit=plus, cases=(
            {"input": {"value": 2}, "expected": {"data": {"value": 3}}},
        )).run()
        assert agent.ok and report.ok
        nested = twice.run({"value": 1})
        assert nested.ok and nested.data == {"value": 3}
        verify(wallet, direct, failed, async_result, agent, report, nested)


def test_global_nested_and_read_only(tmp_path):
    first = walletkit.Wallet(path=str(tmp_path / "first"))
    second = walletkit.Wallet(path=str(tmp_path / "second"))
    plus.run({"value": 0})
    assert first.activate() is first
    try:
        with pytest.raises(walletkit.ConfigurationError):
            second.activate()
        a = plus.run({"value": 1})
        with second:
            with pytest.raises(ValueError):
                with first:
                    b = plus.run({"value": 2})
                    raise ValueError("leave")
            with second:
                c = plus.run({"value": 3})
            d = plus.run({"value": 4})
        e = plus.run({"value": 5})
    finally:
        first.deactivate()
    plus.run({"value": 6})
    verify(first, a, b, e)
    verify(second, c, d)
    reader = walletkit.open(path=str(tmp_path / "first"))
    with pytest.raises(walletkit.ReadOnlyError):
        reader.activate()
    with pytest.raises(walletkit.ReadOnlyError):
        with reader:
            pytest.fail("read-only capture")
    legacy = walletkit.Wallet(first._store, writable=False, timezone=first.timezone)
    verify(legacy, a, b, e)


def test_concurrent_contexts(tmp_path):
    wallets = [walletkit.Wallet(path=str(tmp_path / str(i))) for i in range(2)]
    barrier = Barrier(2, timeout=20)

    def worker(i):
        with wallets[i]:
            barrier.wait()
            return plus.run({"value": i})

    async def task(i):
        with wallets[i]:
            await asyncio.sleep(0)
            return await plus.arun({"value": i})

    async def group():
        return await asyncio.gather(task(0), task(1))

    with ThreadPoolExecutor(max_workers=2) as pool:
        sync = list(pool.map(worker, range(2)))
    parallel = asyncio.run(group())
    for wallet, a, b in zip(wallets, sync, parallel):
        verify(wallet, a, b)


def test_inflight_and_cancel(tmp_path):
    wallet = walletkit.Wallet(path=str(tmp_path))

    async def scenario():
        entered, release = Event(), Event()

        @toolkit.tool
        def wait_for_release(value: int) -> dict:
            entered.set()
            assert release.wait(15)
            return {"value": value}

        with wallet:
            task = asyncio.create_task(wait_for_release.arun({"value": 1}))
            assert await asyncio.to_thread(entered.wait, 10)
        release.set()
        result = await task
        verify(wallet, result)
        entered.clear()
        release.clear()
        with wallet:
            task = asyncio.create_task(wait_for_release.arun({"value": 2}))
            assert await asyncio.to_thread(entered.wait, 10)
            task.cancel()
            release.set()
            with pytest.raises(asyncio.CancelledError):
                await task
        assert wallet.history().total == 2
        assert "cancelled" in {item.status for item in wallet.history()}

    asyncio.run(scenario())


def test_tool_context_receipts(tmp_path):
    @toolkit.tool
    def quote(quantity: int, *, context: toolkit.Context) -> dict:
        """Apply the current menu."""
        if quantity < 0:
            raise ValueError("invalid order")
        return {"total": quantity * context.data["price"]}

    menu = toolkit.Context({"price": 18, "memo": "private-menu-note"}, sources=("menu",))
    with walletkit.capture(path=tmp_path) as wallet:
        first = quote.run({"quantity": 4}, context=menu)
        second = asyncio.run(quote.arun({"quantity": 6}, context=menu))
        failed = asyncio.run(quote.arun({"quantity": -1}, context=menu))
    assert first.data == {"total": 72} and second.data == {"total": 108}
    assert not failed.ok
    reader = walletkit.open(path=tmp_path)
    verify(reader, first, second, failed)
    for result in (first, second, failed):
        restored = reader.execution(result.execution_id).result()
        assert restored.meta["context"] == {"fingerprint": menu.fingerprint, "sources": ["menu"]}
        assert "private-menu-note" not in str(restored.evidence())
        assert restored.evidence() == result.evidence()


def test_tool_signatures_reject_incompatible_context(tmp_path, monkeypatch):
    from agentic_wallet.integrations import agentic_systems as adapter

    adapter.disable()
    cls = type(plus)
    original = cls.run

    def old(self, input=None):
        return original(self, input)

    def incompatible(self, input=None, context=None):
        return original(self, input, context=context)

    try:
        monkeypatch.setattr(cls, "run", incompatible)
        with pytest.raises(RuntimeError, match="Unsupported SDK signature"):
            adapter.enable(wallet_factory=lambda: None)
        assert not adapter.status()["enabled"]
        monkeypatch.setattr(cls, "run", old)
        adapter.enable(wallet_factory=lambda: None)
        assert plus.run({"value": 2}).data == {"value": 3}
    finally:
        adapter.disable()
