import json
import subprocess
from types import SimpleNamespace
from unittest.mock import Mock, patch
import pytest
import agentic_wallet as aw
from agentic_wallet import cli
from agentic_wallet import monitor


def test_cli_configure_dispatches_only_explicit_settings(monkeypatch, capsys):
    configure = Mock(return_value='config.json')
    monkeypatch.setattr(aw, 'configure', configure)
    monkeypatch.setattr('sys.argv', ['agentic-wallet', 'configure', '--s3', 's3://test/prefix/', '--timezone', 'UTC'])
    cli.main()
    configure.assert_called_once_with(s3='s3://test/prefix/', timezone='UTC')
    assert capsys.readouterr().out.strip() == 'config.json'


def test_cli_doctor_returns_json_without_enabling_capture(monkeypatch, capsys):
    handle = Mock()
    handle.status.return_value.to_dict.return_value = {'mode': 'read-only'}
    monkeypatch.setattr(aw, 'open', Mock(return_value=handle))
    monkeypatch.setattr(aw, 'activate', Mock(side_effect=AssertionError('Unexpected capture')))
    monkeypatch.setattr('sys.argv', ['agentic-wallet', 'doctor'])
    cli.main()
    assert json.loads(capsys.readouterr().out) == {'mode': 'read-only'}


@pytest.mark.parametrize('error', [None, KeyboardInterrupt(), OSError('Server failed')])
def test_cli_monitor_stops_owned_service_on_exit(monkeypatch, error):
    handle = Mock()
    handle._process.wait.side_effect = error
    wallet = Mock()
    wallet.monitor.return_value = handle
    monkeypatch.setattr(aw, 'open', Mock(return_value=wallet))
    monkeypatch.setattr('sys.argv', ['agentic-wallet', 'monitor', '--port', '8768', '--base-url', '/user/demo/'])
    if isinstance(error, OSError):
        with pytest.raises(OSError):
            cli.main()
    else:
        cli.main()
    wallet.monitor.assert_called_once_with(port=8768, base_url='/user/demo/')
    handle.stop.assert_called_once()


def test_cli_requires_an_explicit_command(monkeypatch):
    monkeypatch.setattr('sys.argv', ['agentic-wallet'])
    with pytest.raises(SystemExit) as caught:
        cli.main()
    assert caught.value.code == 2


def test_monitor_stop_kills_only_its_owned_process_after_timeout():
    process = Mock()
    process.poll.return_value = None
    process.wait.side_effect = [subprocess.TimeoutExpired('streamlit', 5), 0]
    handle = monitor.Monitor('/proxy/', 'http://127.0.0.1/', 'test.log', process, ('test',))
    with patch.dict(monitor._SERVERS, {('test',): handle}, clear=True):
        handle.stop()
        assert ('test',) not in monitor._SERVERS
    process.terminate.assert_called_once()
    process.kill.assert_called_once()


def test_monitor_launch_timeout_cleans_up_process(monkeypatch):
    wallet = SimpleNamespace(_validate_scope=Mock(), location='s3://test/scope/', timezone='UTC',
        identity=SimpleNamespace(person='test', domain='domain', space='space'),
        _store=SimpleNamespace(_base_uri='s3://test/'))
    process = Mock()
    process.poll.return_value = None
    process.wait.return_value = 0
    with patch.object(monitor.socket, 'socket') as sock, \
         patch.object(monitor.subprocess, 'Popen', return_value=process), \
         patch.object(monitor.time, 'monotonic', side_effect=[0, 21]):
        sock.return_value.__enter__.return_value.connect_ex.return_value = 1
        with pytest.raises(RuntimeError, match='did not become ready'):
            monitor.launch(wallet, port=8769, base_url='/test/')
    process.terminate.assert_called_once()


def test_monitor_missing_extra_does_not_access_aws():
    wallet = Mock()
    with patch.object(monitor.importlib.util, 'find_spec', return_value=None):
        with pytest.raises(RuntimeError, match='monitor'):
            monitor.launch(wallet)
    wallet._validate_scope.assert_not_called()


@pytest.mark.parametrize('base', ['ftp://example/', 'https:///missing-host', 'http://user:secret@example/',
                                '/path#fragment', '/path?token=secret', '//example/', 42])
def test_proxy_url_rejects_unsafe_or_invalid_bases(base):
    with pytest.raises(ValueError):
        monitor.proxy_url(8767, base)


def test_proxy_url_honors_explicit_base_over_environment(monkeypatch):
    monkeypatch.setenv('JUPYTERHUB_SERVICE_PREFIX', '/user/demo/')
    assert monitor.proxy_url(8767) == '/user/demo/proxy/8767/'
    assert monitor.proxy_url(8767, '/explicit/') == '/explicit/proxy/8767/'
