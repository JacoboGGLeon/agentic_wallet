"""Exercise durable boundaries using temporary local data and an in-memory S3 client."""
from io import BytesIO
from unittest.mock import Mock
from uuid import uuid4

import pytest
from botocore.exceptions import ClientError

import agentic_wallet as walletkit
from agentic_wallet import _storage


def test_budget_boundaries(tmp_path):
    with walletkit.capture(path=tmp_path) as handle:
        budget = handle.budget(name="morning", limit=2)
        assert budget.remaining() == 2
        budget.check_available(2)
        for invalid in (True, 0, -1):
            with pytest.raises(ValueError):
                budget.check_available(invalid)
        assert budget.used() == 0
        first = budget.reserve()
        assert budget.remaining() == 1
        assert first != budget.reserve()
        assert budget.used() == 2 and budget.remaining() == 0
        with pytest.raises(walletkit.BudgetExceeded):
            budget.reserve()
    with walletkit.capture(path=tmp_path) as handle:
        assert handle.budget(name="morning", limit=2).remaining() == 0
        assert handle.budget(name="evening", limit=2).remaining() == 2


def test_local_immutable_record(tmp_path):
    with walletkit.capture(path=tmp_path / "one") as handle:
        key = uuid4()
        uri = handle._store.record("order", {"quantity": 4}, record_id=key)
        assert handle._store.record("order", {"quantity": 4}, record_id=key) == uri
        with pytest.raises(ClientError, match="PreconditionFailed"):
            handle._store.record("order", {"quantity": 12}, record_id=key)
        assert handle._store.read_json(uri)["payload"] == {"quantity": 4}
    with walletkit.capture(path=tmp_path / "two") as other:
        with pytest.raises(ValueError):
            other._store.read_json(uri)


def test_s3_ownership_and_conditional_create(monkeypatch):
    session = Mock()
    monkeypatch.setattr(_storage, "_ada_identity", lambda session: ("owner", "fixture", "domain", "space"))
    store = _storage.S3Store("s3://bakery/shift/", session=session)
    client = session.client.return_value
    key = uuid4()
    uri = store.record("order", {"quantity": 4}, record_id=key)
    sent = client.put_object.call_args.kwargs
    assert sent.get("IfNoneMatch") == "*"
    assert sent["Bucket"] == "bakery"
    assert sent["Key"] == f"shift/owner/domains/domain/spaces/space/records/order/by-id/{key}.json"
    for foreign in (uri.replace("bakery", "another"), uri.replace("/owner/", "/other/")):
        client.get_object.return_value = {"Body": BytesIO(b"{}")}
        with pytest.raises(ValueError):
            store.read_json(foreign)
    client.get_object.assert_not_called()
    client.get_object.return_value = {"Body": BytesIO(sent["Body"])}
    assert store.read_json(uri)["payload"] == {"quantity": 4}


def test_identity_change(tmp_path, monkeypatch):
    owner = walletkit.Wallet(path=tmp_path)
    monkeypatch.setattr(owner._store, "resolve_identity", lambda: ("other", "user", "d", "s"))
    with pytest.raises(walletkit.ScopeChangedError):
        owner.activate()
