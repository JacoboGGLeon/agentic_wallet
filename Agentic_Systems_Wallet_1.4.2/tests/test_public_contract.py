"""Public grammar, machine-readable snapshots and negative input contracts."""
import inspect
import json
from typing import get_type_hints
from unittest.mock import patch
from uuid import uuid4
import pytest
import agentic_wallet as aw


@pytest.fixture
def wallet():
    # Collection of test_native_api installs the shared synthetic AWS transport.
    import test_native_api
    import agentic_wallet._api as api
    if api._PROCESS is not None:
        api._PROCESS.deactivate()
    aw.configure(s3=f's3://offline-wallet-tests/public/{uuid4().hex}/')
    handle = aw.activate()
    yield handle
    handle.deactivate()


@pytest.mark.parametrize('name', [None, '', 'A', 'bad/name', [], 42, 'a' * 81])
def test_invalid_budget_names_do_not_write(wallet, name):
    with patch.object(wallet._store, 'record') as record:
        with pytest.raises(ValueError):
            wallet.budget(name=name, limit=2)
        record.assert_not_called()


@pytest.mark.parametrize('limit', [0, -1, True, 1.5, '30', None])
def test_invalid_budget_limits_do_not_write(wallet, limit):
    with patch.object(wallet._store, 'record') as record:
        with pytest.raises(ValueError):
            wallet.budget(name='valid', limit=limit)
        record.assert_not_called()


@pytest.mark.parametrize('spec', [[], 'text', 1, True])
def test_spec_is_a_json_dictionary(wallet, spec):
    with patch.object(wallet._store, 'record') as record:
        with pytest.raises(TypeError):
            wallet.budget(name='valid', limit=2, spec=spec)
        record.assert_not_called()


def test_budget_reports_are_stable_independent_snapshots(wallet):
    budget = wallet.budget(name='snapshot', limit=2)
    snapshot = budget.status()
    with patch.object(wallet._store, 'read', side_effect=AssertionError('Unexpected I/O')), \
         patch.object(wallet._store, 'list_records', side_effect=AssertionError('Unexpected I/O')):
        assert set(snapshot.to_dict()) == {'id', 'name', 'limit', 'used', 'remaining', 'exhausted'}
        assert json.loads(snapshot.to_json())['remaining'] == 2
        assert 'snapshot' in snapshot._repr_html_()
        changed = snapshot.to_dict()
        changed['remaining'] = 999
        assert snapshot.remaining == 2
    budget.reserve()
    assert snapshot.used == 0 and budget.status().used == 1


def test_entrypoint_types_and_keyword_only_configuration(wallet):
    assert get_type_hints(aw.Wallet.budget)['return'] is aw.Budget
    assert get_type_hints(aw.Budget.status)['return'] is aw.BudgetStatus
    parameters = inspect.signature(aw.Wallet.budget).parameters
    assert all(parameter.kind is inspect.Parameter.KEYWORD_ONLY
               for name, parameter in parameters.items() if name != 'self')
    from agentic_wallet.budget import RequestBudget
    assert RequestBudget is aw.Budget  # 1.2.x compatibility, not required for new code.
