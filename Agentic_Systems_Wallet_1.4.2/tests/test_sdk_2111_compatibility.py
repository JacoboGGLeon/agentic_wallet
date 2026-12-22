"""Strict compatibility accepts explicit SDK versions only."""
import pytest
import agentic_wallet as aw
from agentic_wallet.integrations import agentic_systems as adapter


@pytest.mark.parametrize('sdk_version', ['2.1.10', '2.1.11', '2.2.0'])
def test_supported_sdk_identity_is_reported(tmp_path, monkeypatch, sdk_version):
    adapter.disable()
    monkeypatch.setattr(adapter, 'version', lambda name: sdk_version)
    with aw.capture(path=tmp_path):
        assert adapter.status()['enabled']
        assert adapter.status()['sdk_version'] == sdk_version


@pytest.mark.parametrize('sdk_version', ['2.1.9', '2.1.12', '3.0.0'])
def test_unverified_sdk_is_rejected(tmp_path, monkeypatch, sdk_version):
    adapter.disable()
    monkeypatch.setattr(adapter, 'version', lambda name: sdk_version)
    with pytest.raises(RuntimeError, match='2.1.10, 2.1.11 or 2.2.0'):
        adapter.enable()
