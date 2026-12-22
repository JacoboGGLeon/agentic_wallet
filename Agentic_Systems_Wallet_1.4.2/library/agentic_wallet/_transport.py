"""Opt-in process transport guards. No model keys, headers or bodies are read."""
from contextlib import contextmanager
from functools import wraps
from threading import RLock
from urllib.parse import urlsplit
import re

from .errors import ConfigurationError

_LOCK = RLock()
_GUARDS = []
_STRICT = []
_INSTALLED = False
_PROVIDERS = {'openai-runtime', 'ollama-runtime', 'bedrock-runtime', 'vllm-runtime'}


def _route(provider, endpoint):
    if provider not in _PROVIDERS:
        raise ValueError('provider must be openai-runtime, ollama-runtime, bedrock-runtime or vllm-runtime')
    if endpoint is None:
        endpoint = {'openai-runtime': 'https://api.openai.com/v1',
                    'vllm-runtime': 'http://127.0.0.1:8000/v1',
                    'ollama-runtime': 'http://127.0.0.1:11434'}.get(provider)
    if endpoint is None:
        return None
    parsed = urlsplit(endpoint)
    if (parsed.scheme not in {'http', 'https'} or not parsed.hostname
            or parsed.username or parsed.password or parsed.query or parsed.fragment
            or any(part in {'.', '..'} for part in parsed.path.split('/'))):
        raise ValueError('endpoint must be a plain HTTP(S) URL without credentials, query or fragment')
    return parsed.scheme, parsed.hostname.lower(), parsed.port, parsed.path.rstrip('/')


def _matches(provider, route, method, url):
    if str(method).upper() != 'POST':
        return False
    parsed = urlsplit(str(url))
    if route is not None:
        scheme, host, port, base = route
        actual_port = parsed.port or (443 if parsed.scheme == 'https' else 80)
        expected_port = port or (443 if scheme == 'https' else 80)
        if (parsed.scheme, parsed.hostname, actual_port) != (scheme, host, expected_port):
            return False
        if base and parsed.path != base and not parsed.path.startswith(base + '/'):
            return False
    elif not re.fullmatch(r'bedrock-runtime(?:-fips)?\.[a-z0-9-]+\.amazonaws\.com(?:\.cn)?', parsed.hostname or ''):
        return False
    path = parsed.path.rstrip('/')
    if provider == 'bedrock-runtime':
        return bool(re.fullmatch(r'/model/[^/]+/(converse|converse-stream|invoke|invoke-with-response-stream)', path))
    if provider in {'openai-runtime', 'vllm-runtime'}:
        return path.endswith(('/chat/completions', '/responses', '/embeddings', '/completions'))
    return path.endswith(('/chat/completions', '/api/chat', '/api/generate', '/api/embed', '/api/embeddings', '/embeddings'))


def _enter_budget(budget):
    budget._validate_scope()
    _install()
    with _LOCK:
        if any(other is not budget for other in _STRICT) or any(g[0] is not budget for g in _GUARDS):
            raise ConfigurationError("Another process-wide budget is active.")
        _STRICT.append(budget)


def _exit_budget(budget):
    with _LOCK:
        if not _STRICT or _STRICT[-1] is not budget:
            raise ConfigurationError("No matching budget context.")
        _STRICT.pop()


def _reserve(request, *, boto=False):
    with _LOCK:
        guards = [entry for entry in _GUARDS if _matches(entry[1], entry[2], request.method, request.url)]
        if _STRICT and str(request.method).upper() == "POST":
            parsed = urlsplit(str(request.url))
            # Botocore also carries Wallet storage and AWS identity requests.
            if not boto or parsed.path.startswith("/model/") or (parsed.hostname or "").startswith("bedrock-runtime"):
                if any(_matches(p, _route(p, None), request.method, request.url) for p in _PROVIDERS):
                    guards.append((_STRICT[-1], None, None))
                if not guards:
                    raise ConfigurationError("Uncovered POST. Declare the inference route with budget.protect().")
    # Nested guards of the same budget reserve once, not once per nesting level.
    budgets = {id(entry[0]): entry[0] for entry in guards}
    if len(budgets) > 1:
        raise ConfigurationError('Overlapping inference routes have different wallet budgets.')
    for budget in budgets.values():
        prior = getattr(request, '_agentic_wallet_reserved', None)
        if prior is not None:
            delattr(request, '_agentic_wallet_reserved')
            if prior is not budget:
                raise ConfigurationError('Session hook and process guard use different budgets.')
            continue
        budget.reserve()


def _sync_hook(request):
    _reserve(request)


async def _async_hook(request):
    import asyncio
    # Complete the admitted reservation even when cancellation arrives; it must
    # never escape accounting while a background S3 operation is still running.
    task = asyncio.create_task(asyncio.to_thread(_reserve, request))
    try:
        await asyncio.shield(task)
    except asyncio.CancelledError:
        await task
        raise


def _install():
    global _INSTALLED
    with _LOCK:
        if _INSTALLED:
            return
        import httpx
        from botocore.httpsession import URLLib3Session
        original_sync = httpx.Client.send
        original_async = httpx.AsyncClient.send
        original_boto = URLLib3Session.send

        @wraps(original_sync)
        def send(client, *args, **kwargs):
            with _LOCK:
                hooks = client.event_hooks.setdefault('request', [])
                if _sync_hook not in hooks:
                    hooks.append(_sync_hook)
            return original_sync(client, *args, **kwargs)

        @wraps(original_async)
        async def asend(client, *args, **kwargs):
            with _LOCK:
                hooks = client.event_hooks.setdefault('request', [])
                if _async_hook not in hooks:
                    hooks.append(_async_hook)
            return await original_async(client, *args, **kwargs)

        @wraps(original_boto)
        def bsend(client, request, *args, **kwargs):
            _reserve(request, boto=True)
            return original_boto(client, request, *args, **kwargs)

        httpx.Client.send = send
        httpx.AsyncClient.send = asend
        URLLib3Session.send = bsend
        _INSTALLED = True


@contextmanager
def protect(budget, *, provider, endpoint=None):
    """Guard matching inference traffic process-wide, including SDK worker threads.

    Enter before starting work; leave after its workers/streams finish. S3/STS,
    catalog and health requests are excluded. Other processes need their own guard
    but may share the same persistent budget. This is not a network sandbox.
    """
    route = _route(provider, endpoint)
    budget._validate_scope()
    _install()
    entry = [budget, provider, route]
    with _LOCK:
        if _STRICT and _STRICT[-1] is not budget:
            raise ConfigurationError("Another process-wide budget is active.")
        for previous in _GUARDS:
            if previous[1:] == entry[1:] and previous[0] is not budget:
                raise ConfigurationError('This inference route already has a different active budget.')
        _GUARDS.append(entry)
    try:
        yield budget
    finally:
        with _LOCK:
            for index, previous in enumerate(_GUARDS):
                if previous is entry:
                    del _GUARDS[index]
                    break
