"""Focused reproductions against the installed wheel; no AWS or inference."""
import asyncio
import time
from types import SimpleNamespace
from unittest.mock import patch

from agentic_wallet._api import Wallet
from agentic_wallet._reports import Execution
from agentic_wallet.budget import RequestBudget
from agentic_wallet.errors import ScopeChangedError
from agentic_wallet.integrations import agentic_systems as integration


def budget_scope():
    class Store:
        user_uri = 's3://test/person/domains/domain/spaces/space/'
        def record(self, *args, **kwargs):
            return 'stored'
        def list_records(self, *args):
            return []
    class Handle:
        _writable = True
        _store = Store()
        def _validate_scope(self):
            raise ScopeChangedError('Identity changed')
    budget = RequestBudget(Handle(), name='test', limit=1, spec={})
    assert budget.reserve() == 'stored'
    print('CONFIRMED: budget writes despite invalid handle scope')


def false_output():
    execution = Execution(SimpleNamespace(), {'evidence': {'data': False}})
    assert execution.output is None
    print('CONFIRMED: valid False output becomes None')


def timestamp_order():
    store = SimpleNamespace(employee_id='p', _domain_id='d', space_id='s',
                            identity_source='test', user_uri='s3://test/')
    wallet = Wallet(store, writable=False, timezone='UTC')
    rows = [
        SimpleNamespace(recorded_at=SimpleNamespace(isoformat=lambda: '2026-01-01T00:00:00Z'),
                        record_id='newer', payload={'call_id': 'newer', 'started_at': '2026-01-01T00:00:00+00:00'}),
        SimpleNamespace(recorded_at=SimpleNamespace(isoformat=lambda: '2026-01-01T00:00:00Z'),
                        record_id='older', payload={'call_id': 'older', 'started_at': '2026-01-01T01:00:00+02:00'}),
    ]
    store.list_records = lambda kind: ['0', '1'] if kind == 'agentic.started' else []
    store.read = lambda uri: rows[int(uri)]
    wallet._validate_scope = lambda: None
    assert wallet._events()[0]['record_id'] == 'older'
    print('CONFIRMED: history sorts ISO strings instead of instants')


async def async_blocking():
    class Store:
        def record(self, *args, **kwargs):
            time.sleep(.15)
    async def business(self):
        return SimpleNamespace(evidence=lambda: {'status': 'ok'})
    started = time.perf_counter()
    async def heartbeat():
        await asyncio.sleep(.01)
        return time.perf_counter() - started
    with patch.object(integration, '_WALLET_FACTORY', return_value=Store()):
        _, delay = await asyncio.gather(
            integration._async(business)(SimpleNamespace(name='test', kind='agent')),
            heartbeat())
    assert delay > .12, delay
    print(f'CONFIRMED: arun start blocks event loop; heartbeat delayed {delay:.3f}s')


if __name__ == '__main__':
    budget_scope()
    false_output()
    timestamp_order()
    asyncio.run(async_blocking())
