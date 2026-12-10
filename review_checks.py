"""Regressions against the installed wheel; no AWS or inference."""
import asyncio
from contextvars import ContextVar
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch, Mock
from agentic_wallet._api import Wallet
from agentic_wallet._reports import Execution
from agentic_wallet.budget import RequestBudget
from agentic_wallet.errors import ScopeChangedError, RecordingError
from agentic_wallet.integrations import agentic_systems as integration


class Regressions(unittest.TestCase):
    def test_dashboard_renders_empty_values_explicitly(self):
        from agentic_wallet import _monitor_app as app
        with patch.object(app, 'st', Mock()) as ui:
            for value, expected in (([], '[]'), ({}, '{}'), ('', '""')):
                app.render_data(value)
                ui.code.assert_called_with(expected, language='json')
            app.render_data({'empty': '', 'items': [], 'enabled': False, 'count': 0})
            rows = ui.dataframe.call_args.args[0]
            self.assertEqual([row['Valor'] for row in rows], ['""', 'No', '0'])
            ui.code.assert_called_with('[]', language='json')

    def test_budget_validates_before_create_read_and_reserve(self):
        calls = []
        class Store:
            user_uri = 's3://test/person/domains/domain/spaces/space/'
            def record(self, *args, **kwargs):
                calls.append('write')
                return 'stored'
            def list_records(self, *args):
                calls.append('list')
                return []
        class Handle:
            _writable = True
            _store = Store()
            changed = True
            def _validate_scope(self):
                if self.changed:
                    raise ScopeChangedError('Identity changed')
        handle = Handle()
        with self.assertRaises(ScopeChangedError):
            RequestBudget(handle, name='test', limit=1, spec={})
        self.assertEqual(calls, [])
        handle.changed = False
        budget = RequestBudget(handle, name='test', limit=1, spec={})
        self.assertEqual(budget.used(), 0)
        self.assertEqual(budget.reserve(), 'stored')
        calls.clear()
        handle.changed = True
        for operation in (budget.used, budget.reserve):
            with self.assertRaises(ScopeChangedError):
                operation()
        self.assertEqual(calls, [])

    def test_falsy_outputs_survive_exports_and_activity(self):
        for value in (False, 0, [], {}, ''):
            with self.subTest(value=value):
                evidence = {'data': value, 'text': 'fallback',
                            'messages': [{'role': 'user', 'content': 'input'}]}
                execution = Execution(SimpleNamespace(to_dict=lambda: {}), {'evidence': evidence})
                self.assertEqual(execution.output, value)
                self.assertIs(type(execution.output), type(value))
                self.assertEqual(execution.to_dict()['output'], value)
                self.assertEqual(execution.activity()['messages'][0]['output'], value)
                if isinstance(value, (dict, list)):
                    self.assertIsNot(execution.output, evidence['data'])
        for evidence in ({'data': None, 'text': 'fallback'}, {'text': 'fallback'}):
            self.assertEqual(Execution(SimpleNamespace(), {'evidence': evidence}).output, 'fallback')

    def test_history_orders_instants_with_stable_ties(self):
        store = SimpleNamespace(employee_id='p', _domain_id='d', space_id='s',
                                identity_source='test', user_uri='s3://test/')
        wallet = Wallet(store, writable=False, timezone='UTC')
        rows = []
        for ident, when in [('b', '2026-01-01T00:00:00Z'),
                            ('a', '2026-01-01T01:00:00+01:00'),
                            ('older', '2026-01-01T01:00:00+02:00')]:
            rows.append(SimpleNamespace(recorded_at=SimpleNamespace(isoformat=lambda: '2026-01-01T00:00:00Z'),
                        record_id=ident, payload={'call_id': ident, 'started_at': when}))
        store.list_records = lambda kind: ['0', '1', '2'] if kind == 'agentic.started' else []
        store.read = lambda uri: rows[int(uri)]
        wallet._validate_scope = lambda: None
        self.assertEqual([row['record_id'] for row in wallet._events()], ['b', 'a', 'older'])


class AsyncRegressions(unittest.IsolatedAsyncioTestCase):
    async def test_io_runs_off_loop_with_context(self):
        loop_thread = threading.get_ident()
        marker = ContextVar('test_scope', default=None)
        token = marker.set('scope')
        calls = []
        class Store:
            def record(self, kind, payload, **kwargs):
                calls.append((kind, threading.get_ident(), marker.get()))
        def factory():
            calls.append(('identity', threading.get_ident(), marker.get()))
            return Store()
        test = self
        async def business(self):
            test.assertEqual(threading.get_ident(), loop_thread)
            return SimpleNamespace(evidence=lambda: {'status': 'ok'})
        try:
            with patch.object(integration, '_WALLET_FACTORY', factory):
                await integration._async(business)(SimpleNamespace(name='test', kind='agent'))
        finally:
            marker.reset(token)
        self.assertEqual([row[0] for row in calls], ['identity', 'agentic.started', 'agentic.result'])
        self.assertTrue(all(row[1] != loop_thread and row[2] == 'scope' for row in calls))

    async def test_cancel_during_io_drains_without_duplicate_terminal(self):
        loop = asyncio.get_running_loop()
        for stage in ('identity', 'agentic.started', 'agentic.result', 'agentic.exception'):
            with self.subTest(stage=stage):
                entered, release = asyncio.Event(), threading.Event()
                records, business_calls = [], []
                def block(kind):
                    if kind == stage:
                        loop.call_soon_threadsafe(entered.set)
                        if not release.wait(5):
                            raise TimeoutError('Worker was not released')
                class Store:
                    def record(self, kind, payload, **kwargs):
                        block(kind)
                        records.append((kind, payload.get('status')))
                def factory():
                    block('identity')
                    return Store()
                failure = ValueError('Business failure')
                async def business(self):
                    business_calls.append(True)
                    if stage == 'agentic.exception':
                        raise failure
                    return SimpleNamespace(evidence=lambda: {'status': 'ok'})
                with patch.object(integration, '_WALLET_FACTORY', factory):
                    task = asyncio.create_task(integration._async(business)(SimpleNamespace(name='test', kind='agent')))
                    try:
                        await asyncio.wait_for(entered.wait(), 3)
                        task.cancel()
                        await asyncio.sleep(0)
                        task.cancel()
                        await asyncio.sleep(0)
                    finally:
                        release.set()
                    if stage == 'agentic.exception':
                        with self.assertRaises(ValueError) as caught:
                            await task
                        self.assertIs(caught.exception, failure)
                    else:
                        with self.assertRaises(asyncio.CancelledError):
                            await task
                expected = [] if stage == 'identity' else [('agentic.started', None),
                    ('agentic.result', 'ok') if stage == 'agentic.result' else
                    ('agentic.exception', 'exception' if stage == 'agentic.exception' else 'cancelled')]
                self.assertEqual(records, expected)
                self.assertEqual(bool(business_calls), stage in ('agentic.result', 'agentic.exception'))

    async def test_business_cancellation_persists_off_loop(self):
        ready, records = asyncio.Event(), []
        loop_thread = threading.get_ident()
        class Store:
            def record(self, kind, payload, **kwargs):
                records.append((kind, payload.get('status'), threading.get_ident()))
        async def business(self):
            ready.set()
            await asyncio.Event().wait()
        with patch.object(integration, '_WALLET_FACTORY', return_value=Store()):
            task = asyncio.create_task(integration._async(business)(SimpleNamespace(name='test', kind='agent')))
            await asyncio.wait_for(ready.wait(), 3)
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await task
        self.assertEqual([(k, s) for k, s, _ in records], [('agentic.started', None), ('agentic.exception', 'cancelled')])
        self.assertTrue(all(thread != loop_thread for _, _, thread in records))

    async def test_async_storage_errors_preserve_result(self):
        for stage in ('agentic.started', 'agentic.result'):
            with self.subTest(stage=stage):
                business_calls = []
                result = SimpleNamespace(evidence=lambda: {'status': 'ok'})
                class Store:
                    def record(self, kind, payload, **kwargs):
                        if kind == stage:
                            raise OSError('Storage unavailable')
                async def business(self):
                    business_calls.append(True)
                    return result
                with patch.object(integration, '_WALLET_FACTORY', return_value=Store()):
                    with self.assertRaises(RecordingError) as caught:
                        await integration._async(business)(SimpleNamespace(name='test', kind='agent'))
                self.assertEqual(caught.exception.stage, 'start' if stage == 'agentic.started' else 'finish')
                self.assertEqual(bool(business_calls), stage == 'agentic.result')
                if business_calls:
                    self.assertIs(caught.exception.result, result)


if __name__ == '__main__':
    unittest.main(verbosity=2)
