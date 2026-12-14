"""Wallet-owned budgets with actual boto3 event emitters and simulated S3."""
import unittest
from types import SimpleNamespace
from unittest.mock import patch
import test_native_api as fixture
import boto3

aw = fixture.aw


class WalletBudget(unittest.TestCase):
    def setUp(self):
        import agentic_wallet._api as api
        if api._PROCESS is not None:
            api._PROCESS.deactivate()
        aw.configure(s3=f's3://offline-wallet-tests/unified/{self._testMethodName}/')
        self.wallet = aw.activate()
        self.session = boto3.Session(region_name='us-east-1')

    def tearDown(self):
        self.wallet.detach_budget(session=self.session)
        self.wallet.deactivate()

    def test_repeat_configuration_reuses_budget_and_charges_once(self):
        budget = self.wallet.budget(name='test', limit=3, session=self.session, spec={'model': 'test'})
        again = self.wallet.budget(name='test', limit=3, session=self.session, spec={'model': 'test'})
        self.assertIs(again, budget)
        client = self.session.client('bedrock-runtime')
        responses = client.meta.events.emit('before-send.bedrock-runtime.Converse', request=SimpleNamespace())
        self.assertTrue(all(response is None for _, response in responses))
        self.assertEqual(budget.used(), 1)
        self.assertEqual(budget.remaining(), 2)
        self.session.events.emit('before-send.sts.GetCallerIdentity', request=SimpleNamespace())
        self.assertEqual(budget.used(), 1)

    def test_preflight_and_status_do_not_reserve(self):
        budget = self.wallet.budget(name='test', limit=1)
        budget.check_available()
        snapshot = budget.status()
        self.assertIsInstance(budget, aw.Budget)
        self.assertIsInstance(snapshot, aw.BudgetStatus)
        self.assertEqual(snapshot.to_dict()['remaining'], 1)
        self.assertEqual(budget.used(), 0)
        budget.reserve()
        self.assertEqual(snapshot.used, 0)
        self.assertEqual(snapshot.remaining, 1)
        self.assertFalse(snapshot.exhausted)
        self.assertTrue(budget.status().exhausted)
        with self.assertRaises(AttributeError):
            snapshot.used = 1
        for attribute, value in (('limit', 100), ('name', 'other'), ('budget_id', 'other')):
            with self.assertRaises(AttributeError):
                setattr(budget, attribute, value)
        with self.assertRaises(aw.BudgetExceeded):
            budget.check_available()
        self.assertEqual(budget.remaining(), 0)
        self.assertEqual(self.wallet.history().total, 0)
        for value in (0, -1, True, 1.5):
            with self.assertRaises(ValueError):
                budget.check_available(value)

    def test_one_budget_aggregates_several_sessions(self):
        other = boto3.Session(region_name='us-east-1')
        budget = self.wallet.budget(name='shared', limit=3, session=self.session)
        try:
            self.assertIs(budget, self.wallet.budget(name='shared', limit=3, session=other))
            for session in (self.session, other):
                session.events.emit('before-send.bedrock-runtime.Converse', request=SimpleNamespace())
            self.assertEqual(budget.used(), 2)
            self.wallet.detach_budget(session=self.session)
            self.session.events.emit('before-send.bedrock-runtime.Converse', request=SimpleNamespace())
            self.assertEqual(budget.used(), 2)
            other.events.emit('before-send.bedrock-runtime.Converse', request=SimpleNamespace())
            self.assertEqual(budget.remaining(), 0)
        finally:
            self.wallet.detach_budget(session=other)

    def test_persistent_settings_cannot_reset_and_old_hook_survives_conflict(self):
        budget = self.wallet.budget(name='test', limit=2, session=self.session, spec={'model': 'test'})
        for change in ({'limit': 3}, {'spec': {'model': 'other'}}):
            args = dict(name='test', limit=2, session=self.session, spec={'model': 'test'})
            args.update(change)
            with self.assertRaises(ValueError):
                self.wallet.budget(**args)
        self.session.events.emit('before-send.bedrock-runtime.Converse', request=SimpleNamespace())
        self.assertEqual(budget.used(), 1)
        with aw.capture() as other:
            recovered = other.budget(name='test', limit=2, spec={'model': 'test'})
            self.assertEqual(recovered.used(), 1)

    def test_binding_rejects_other_budgets_and_other_wallets(self):
        self.wallet.budget(name='first', limit=2, session=self.session)
        with self.assertRaises(aw.ConfigurationError):
            self.wallet.budget(name='second', limit=2, session=self.session)
        with aw.capture() as other:
            with self.assertRaises(aw.ConfigurationError):
                other.budget(name='first', limit=2, session=self.session)
            with self.assertRaises(aw.ConfigurationError):
                other.detach_budget(session=self.session)
        self.assertTrue(self.wallet.detach_budget(session=self.session))
        self.assertFalse(self.wallet.detach_budget(session=self.session))
        second = self.wallet.budget(name='second', limit=2, session=self.session)
        self.session.events.emit('before-send.bedrock-runtime.Converse', request=SimpleNamespace())
        self.assertEqual(second.used(), 1)

    def test_detach_removes_hook_without_deleting_history(self):
        budget = self.wallet.budget(name='test', limit=2, session=self.session)
        client = self.session.client('bedrock-runtime')
        self.session.events.emit('before-send.bedrock-runtime.Converse', request=SimpleNamespace())
        self.wallet.detach_budget(session=self.session)
        self.session.events.emit('before-send.bedrock-runtime.Converse', request=SimpleNamespace())
        client.meta.events.emit('before-send.bedrock-runtime.Converse', request=SimpleNamespace())
        self.assertEqual(budget.used(), 1)

    def test_invalid_and_readonly_configuration_does_not_write(self):
        with patch.object(self.wallet._store, 'record', wraps=self.wallet._store.record) as record:
            with self.assertRaises(TypeError):
                self.wallet.budget(name='test', limit=2, session=object())
            record.assert_not_called()
        with self.assertRaises(TypeError):
            self.wallet.budget(name='test', limit=2, spec=[])
        with self.assertRaises(aw.ReadOnlyError):
            aw.open().budget(name='test', limit=2)

    def test_hook_propagates_scope_change_and_budget_exhaustion(self):
        budget = self.wallet.budget(name='test', limit=1, session=self.session)
        with patch.object(budget, '_validate_scope', side_effect=aw.ScopeChangedError('Changed')):
            with self.assertRaises(aw.ScopeChangedError):
                self.session.events.emit('before-send.bedrock-runtime.Converse', request=SimpleNamespace())
        self.assertEqual(budget.used(), 0)
        self.session.events.emit('before-send.bedrock-runtime.Converse', request=SimpleNamespace())
        with self.assertRaises(aw.BudgetExceeded):
            self.session.events.emit('before-send.bedrock-runtime.Converse', request=SimpleNamespace())


if __name__ == '__main__':
    unittest.main(verbosity=2)
