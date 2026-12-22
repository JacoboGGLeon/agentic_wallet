"""Portable identity, real local persistence and provider transport contracts."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import httpx
import pytest
import agentic_wallet as aw
from agentic_wallet import _storage


def test_personal_studio_owner_without_employee_id(tmp_path):
    metadata = tmp_path / 'metadata.json'
    metadata.write_text(json.dumps({'ResourceArn': 'arn:aws:sagemaker:us-east-2:123456789012:app/d-personal/personal-space/JupyterLab/default'}))
    class Session:
        def client(self, service, **kwargs):
            if service == 'sts':
                return SimpleNamespace(get_caller_identity=lambda: {
                    'Arn': 'arn:aws:sts::123456789012:assumed-role/Personal/default',
                    'Account': '123456789012', 'UserId': 'ROLEID:default'})
            return SimpleNamespace(describe_space=lambda **_: {
                'SpaceSharingSettings': {'SharingType': 'Private'},
                'OwnershipSettings': {'OwnerUserProfileName': 'jacob-personal'}})
    with patch.object(_storage, '_STUDIO_METADATA', metadata):
        first = _storage._ada_identity(Session())
        assert first[0].startswith('studio-')
        assert first[1:] == ('private_space_owner', 'd-personal', 'personal-space')
        assert first == _storage._ada_identity(Session())
        metadata.write_text('{broken')
        with pytest.raises(aw.IdentityError):
            _storage._ada_identity(Session())


@pytest.mark.parametrize('session_name', ['first', 'refreshed'])
def test_local_s3_role_identity_is_stable_without_studio(tmp_path, session_name):
    session = SimpleNamespace(client=lambda _: SimpleNamespace(get_caller_identity=lambda: {
        'Arn': f'arn:aws:sts::123456789012:assumed-role/Personal/{session_name}',
        'Account': '123456789012', 'UserId': f'ROLEID:{session_name}'}))
    with patch.object(_storage, '_STUDIO_METADATA', tmp_path / 'absent'):
        identity = _storage._ada_identity(session)
    import hashlib
    assert identity == ('aws-' + hashlib.sha256(b'123456789012:ROLEID').hexdigest()[:32],
                        'aws_principal', 'aws-123456789012', 'local')


@pytest.fixture
def local_wallet(tmp_path):
    import agentic_wallet._api as api
    if api._PROCESS is not None:
        api._PROCESS.deactivate()
    with aw.capture(path=tmp_path / 'wallet') as wallet:
        yield wallet


def test_local_capture_and_fresh_readback(local_wallet, tmp_path):
    import pydantic
    import agentic_systems as toolkit
    class State(pydantic.BaseModel):
        x: int
        y: int = 0
    @toolkit.tool
    def twice(x: int) -> dict:
        """Double one integer."""
        return {'y': x * 2}
    graph = toolkit.Graph(State)
    graph.add_node('twice', twice)
    graph.add_edge(toolkit.START, 'twice')
    graph.add_edge('twice', toolkit.END)
    result = toolkit.Agent('local_portable', graph=graph).run({'x': 7})
    assert result.ok and result.data['y'] == 14
    assert local_wallet.history().total == 1
    reader = aw.open(path=tmp_path / 'wallet')
    assert reader.location == local_wallet.location
    assert reader.execution(result.execution_id).output['y'] == 14
    with pytest.raises(aw.ReadOnlyError):
        reader.budget(name='forbidden', limit=1)
    with pytest.raises(ValueError):
        reader._store.read_json((tmp_path / 'outside.json').as_uri())


def test_local_concurrent_reservations_and_persistent_settings(local_wallet, tmp_path):
    budget = local_wallet.budget(name='concurrent', limit=3)
    def reserve(_):
        try:
            return budget.reserve()
        except aw.BudgetExceeded:
            return None
    with ThreadPoolExecutor(max_workers=8) as workers:
        successes = [uri for uri in workers.map(reserve, range(12)) if uri]
    assert len(successes) == len(set(successes)) == budget.used() == 3
    with aw.capture(path=tmp_path / 'wallet') as recovered:
        assert recovered.budget(name='concurrent', limit=3).remaining() == 0
        with pytest.raises(ValueError):
            recovered.budget(name='concurrent', limit=4)


@pytest.mark.parametrize(('provider', 'url'), [
    ('vllm-runtime', 'http://127.0.0.1:8000/v1/chat/completions'),
    ('openai-runtime', 'https://api.openai.com/v1/chat/completions'),
    ('ollama-runtime', 'http://127.0.0.1:11434/api/chat'),
    ('ollama-runtime', 'http://127.0.0.1:11434/v1/chat/completions'),
    ('bedrock-runtime', 'https://bedrock-runtime.us-east-2.amazonaws.com/model/qwen/converse'),
])
def test_provider_attempts_failures_cap_and_no_double_charge(local_wallet, provider, url):
    sent = []
    def transport(request):
        sent.append(str(request.url))
        return httpx.Response(500, json={'error': 'synthetic failure'})
    budget = local_wallet.budget(name='transport', limit=2)
    with httpx.Client(transport=httpx.MockTransport(transport)) as client:
        # Clients can exist before entering the guard. Nested guards charge once.
        with budget.protect(provider=provider), budget.protect(provider=provider):
            assert client.post(url).status_code == 500
            assert client.post(url).status_code == 500
            with pytest.raises(aw.BudgetExceeded):
                client.post(url)
        assert client.post(url).status_code == 500
    assert len(sent) == 3 and budget.used() == 2


def test_async_guard_and_non_inference_exclusions(local_wallet):
    budget = local_wallet.budget(name='async', limit=1)
    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(lambda _: httpx.Response(200))) as client:
            with budget.protect(provider='openai-runtime'):
                await client.get('https://api.openai.com/v1/models')
                await client.post('https://another.example/v1/chat/completions')
                await client.post('https://api.openai.com/v1/chat/completions')
                with pytest.raises(aw.BudgetExceeded):
                    await client.post('https://api.openai.com/v1/chat/completions')
    asyncio.run(run())
    assert budget.used() == 1


def test_http_redirects_are_counted_per_network_attempt(local_wallet):
    budget = local_wallet.budget(name='redirect', limit=1)
    sent = []
    def transport(request):
        sent.append(str(request.url))
        return httpx.Response(307, headers={'location': 'https://api.openai.com/v1/responses'})
    with httpx.Client(transport=httpx.MockTransport(transport), follow_redirects=True) as client:
        with budget.protect(provider='openai-runtime'):
            with pytest.raises(aw.BudgetExceeded):
                client.post('https://api.openai.com/v1/chat/completions')
    assert len(sent) == budget.used() == 1


def test_guard_rejects_competing_budget_and_bad_endpoints(local_wallet):
    one = local_wallet.budget(name='one', limit=1)
    two = local_wallet.budget(name='two', limit=1)
    with one.protect(provider='openai-runtime'):
        with pytest.raises(aw.ConfigurationError):
            with two.protect(provider='openai-runtime'):
                pass
    for endpoint in ['https://user:secret@example.com', 'https://example.com/?key=secret', 'file:///tmp/test']:
        with pytest.raises(ValueError):
            with one.protect(provider='ollama-runtime', endpoint=endpoint):
                pass
    assert one.used() == two.used() == 0


@pytest.mark.parametrize('backend', ['local', 's3-simulated'])
@pytest.mark.parametrize('auth', ['v4', 'bearer'])
def test_real_boto_transport_iam_and_api_key(backend, monkeypatch, tmp_path, auth):
    """Real botocore HTTP to a loopback server, never to AWS inference."""
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    import threading
    from botocore.config import Config
    import botocore.session
    import ssl
    import trustme
    seen = []
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            self.rfile.read(int(self.headers['Content-Length']))
            seen.append(self.headers.get('Authorization', '').split(' ', 1)[0])
            body = json.dumps({'output': {'message': {'role': 'assistant', 'content': [{'text': 'ok'}]}},
                               'stopReason': 'end_turn', 'usage': {'inputTokens': 1, 'outputTokens': 1, 'totalTokens': 2},
                               'metrics': {'latencyMs': 1}}).encode()
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        def log_message(self, *args):
            pass
    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    ca = trustme.CA()
    certificate = ca.issue_cert('127.0.0.1')
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    certificate.configure_cert(tls)
    server.socket = tls.wrap_socket(server.socket, server_side=True)
    ca_path = tmp_path / 'ca.pem'
    ca.cert_pem.write_to_path(ca_path)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    endpoint = f'https://127.0.0.1:{server.server_port}'
    monkeypatch.setenv('AWS_BEARER_TOKEN_BEDROCK', 'synthetic-token')
    session = botocore.session.get_session()
    session.set_credentials('synthetic-key', 'synthetic-secret')
    client = session.create_client('bedrock-runtime', region_name='us-east-2', endpoint_url=endpoint, verify=str(ca_path),
                                   config=Config(signature_version=auth, retries={'total_max_attempts': 1}))
    try:
        from uuid import uuid4
        if backend == 's3-simulated':
            import test_native_api  # installs the synthetic boto3 storage session
            location = dict(s3=f's3://offline-wallet-tests/boto/{uuid4().hex}/')
        else:
            location = dict(path=tmp_path / 'wallet')
        args = dict(modelId='synthetic-model', messages=[{'role': 'user', 'content': [{'text': 'hello'}]}])
        with aw.capture(**location) as wallet, wallet.budget(
            name='boto-' + auth, limit=1
        ).protect(provider='bedrock-runtime', endpoint=endpoint):
            assert client.converse(**args)['output']['message']['content'][0]['text'] == 'ok'
        with aw.capture(**location) as wallet:
            budget = wallet.budget(name='boto-' + auth, limit=1)
            assert budget.used() == 1
            with budget.protect(provider='bedrock-runtime', endpoint=endpoint), pytest.raises(aw.BudgetExceeded):
                client.converse(**args)
            assert budget.used() == 1
        assert seen == ['Bearer' if auth == 'bearer' else 'AWS4-HMAC-SHA256']
    finally:
        client.close()
        server.shutdown()
        server.server_close()
        thread.join(timeout=3)


def test_local_configuration_and_scope_change(tmp_path, monkeypatch):
    from agentic_wallet import _local
    monkeypatch.setenv('AGENTIC_WALLET_CONFIG', str(tmp_path / 'config.json'))
    monkeypatch.delenv('AGENTIC_WALLET_S3', raising=False)
    path = tmp_path / 'persistent'
    aw.configure(path=path, timezone='UTC')
    wallet = aw.open()
    assert wallet.location.startswith(path.as_uri()) and wallet.timezone == 'UTC'
    original = _local.local_identity()
    with patch.object(_local, 'local_identity', return_value=('different', *original[1:])):
        with pytest.raises(aw.ScopeChangedError):
            wallet.history()
    with pytest.raises(aw.ConfigurationError):
        aw.open(s3='s3://example-bucket/test', path=path)


def test_local_budget_across_independent_processes(local_wallet, tmp_path):
    import subprocess
    import sys
    budget = local_wallet.budget(name='processes', limit=3)
    code = '''
import json, sys
import agentic_wallet as aw
successes = 0
with aw.capture(path=sys.argv[1]) as wallet:
    budget = wallet.budget(name='processes', limit=3)
    for _ in range(4):
        try:
            budget.reserve()
            successes += 1
        except aw.BudgetExceeded:
            pass
print(json.dumps({'successes': successes}))
'''
    processes = [subprocess.Popen([sys.executable, '-c', code, str(tmp_path / 'wallet')],
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
                 for _ in range(3)]
    results = [process.communicate(timeout=40) for process in processes]
    assert all(process.returncode == 0 for process in processes), results
    assert sum(json.loads(out)['successes'] for out, _ in results) == budget.used() == 3
