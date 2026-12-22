"""Optional method instrumentation for the public Agentic Systems 2.1.10 owners.

No SDK files are changed. Nested SDK work is preserved in the root evidence tree.
"""
import asyncio
import functools
import inspect
import logging
import threading
from contextvars import ContextVar
from datetime import datetime, timezone
from importlib.metadata import version
from uuid import uuid4, uuid5
from agentic_wallet.errors import RecordingError

_GRAPHS = ContextVar("agentic_wallet_graph_definitions", default=None)
_CAPABILITIES = ContextVar("agentic_wallet_capabilities", default=None)
_ACTIVE = ContextVar("agentic_wallet_execution", default=False)
_LOCK = threading.RLock()
_ORIGINALS = {}
_WALLET_FACTORY = None
log = logging.getLogger("agentic_wallet")


def _now():
    return datetime.now(timezone.utc).isoformat()


def _capture_capabilities(owner):
    """Read declarations only; the evidence tree remains the proof of actual use."""
    captured, graphs = _CAPABILITIES.get(), _GRAPHS.get()
    if captured is None:
        return
    prepared = getattr(owner, '_prepared', None)
    if prepared is not None:
        description = prepared.description
        graph = description.get('graph')
        if graph:
            item = {'owner_name': prepared.name, 'owner_kind': prepared.kind,
                    'nodes': list(graph.get('nodes', [])),
                    'edges': [[edge['source'], edge['target']] for edge in graph.get('edges', [])],
                    'conditional_nodes': sorted(graph.get('decisions', {}))}
            if item not in graphs:
                graphs.append(item)
        return
    seen = set()
    def visit(current):
        if id(current) in seen:
            return
        seen.add(id(current))
        if getattr(current, "kind", None) not in {"agent", "system", "environment", "eval"}:
            return
        if getattr(current, 'kind', None) == 'eval':
            visit(current.unit)
            if current.judge is not None:
                visit(current.judge)
        for skill in getattr(current, "skills", ()):
            item = {"owner_name": current.name, "owner_kind": current.kind,
                    "skill_name": skill.name, "version": str(skill.version),
                    "tools": [tool.name for tool in skill.tools]}
            if item not in captured:
                captured.append(item)
        graph = getattr(current, "graph", None)
        if graph is not None:
            item = {"owner_name": current.name, "owner_kind": current.kind,
                    "nodes": sorted(graph.nodes), "edges": sorted([list(edge) for edge in graph.edges]),
                    "conditional_nodes": sorted(getattr(graph, "branches", {}))}
            if item not in graphs:
                graphs.append(item)
            # LangGraph wraps callable owners; inspect declarations without invoking them.
            for spec in graph.nodes.values():
                runnable = getattr(spec, "runnable", None)
                visit(getattr(runnable, "func", runnable))
    visit(owner)


def _begin(owner, method, wallet):
    call_id = uuid4()
    details = getattr(owner, '_prepared', owner)
    payload = {"call_id": str(call_id), "owner_name": details.name,
               "owner_kind": getattr(details, "kind", "tool"), "method": method,
               "sdk": "agentic-systems", "sdk_version": version("agentic-systems"), "started_at": _now()}
    try:
        wallet.record("agentic.started", payload, record_id=uuid5(call_id, "started"))
    except Exception as error:
        raise RecordingError("S3 could not save the start; business execution was not started.", stage="start") from error
    return wallet, call_id, payload


def _finish(wallet, call_id, payload, *, result=None, error=None):
    export_error = None
    terminal = dict(payload, finished_at=_now(), capabilities=list(_CAPABILITIES.get() or []),
                    graph_definitions=list(_GRAPHS.get() or []))
    if error is not None:
        terminal.update(status="cancelled" if isinstance(error, asyncio.CancelledError) else "exception",
                        exception_type=type(error).__name__)
        kind = "agentic.exception"
    else:
        try:
            terminal["evidence"] = result.evidence()
            terminal["status"] = terminal["evidence"].get("status")
        except Exception as exception:
            export_error = exception
            terminal.update(status="evidence_export_failed", exception_type=type(exception).__name__)
        kind = "agentic.result"
    try:
        wallet.record(kind, terminal, record_id=uuid5(call_id, "finished"))
    except Exception as storage_error:
        if error is not None:
            log.exception("S3 could not save the terminal event for %s; preserving the original exception", call_id)
            if hasattr(error, "add_note"):
                error.add_note("Agentic Wallet could not save the terminal evidence in S3.")
            return
        raise RecordingError(
            "Execution finished, but S3 could not save its evidence. The result is available in this exception.result; do not rerun business work blindly.",
            stage="finish", result=result,
        ) from storage_error
    if export_error is not None:
        raise RecordingError("Execution finished, but evidence export failed.", stage="export", result=result) from export_error


def _sync(original, method='run'):
    @functools.wraps(original)
    def run(self, *args, **kwargs):
        if _ACTIVE.get():
            _capture_capabilities(self)
            return original(self, *args, **kwargs)
        wallet = _WALLET_FACTORY()
        if wallet is None:
            return original(self, *args, **kwargs)
        token = _ACTIVE.set(True)
        capabilities_token = _CAPABILITIES.set([])
        graphs_token = _GRAPHS.set([])
        try:
            _capture_capabilities(self)
            wallet, call_id, payload = _begin(self, method, wallet)
            try:
                result = original(self, *args, **kwargs)
            except BaseException as error:
                _finish(wallet, call_id, payload, error=error)
                raise
            _finish(wallet, call_id, payload, result=result)
            return result
        finally:
            _GRAPHS.reset(graphs_token)
            _CAPABILITIES.reset(capabilities_token)
            _ACTIVE.reset(token)
    return run


async def _io(function, *args, **kwargs):
    """Finish an admitted I/O operation off-loop, remembering cancellation.

    A worker cannot be killed by cancelling its awaiter. Drain it before using
    its outcome so a start gets one terminal event and a completed result is
    never replaced by a competing cancellation write.
    """
    task = asyncio.create_task(asyncio.to_thread(function, *args, **kwargs))
    cancellation = None
    while not task.done():
        try:
            await asyncio.shield(task)
        except asyncio.CancelledError as error:
            cancellation = error
    return task.result(), cancellation


def _async(original, method='arun'):
    @functools.wraps(original)
    async def arun(self, *args, **kwargs):
        if _ACTIVE.get():
            _capture_capabilities(self)
            return await original(self, *args, **kwargs)
        wallet, cancellation = await _io(_WALLET_FACTORY)
        if cancellation is not None:
            raise cancellation
        if wallet is None:
            return await original(self, *args, **kwargs)
        token = _ACTIVE.set(True)
        capabilities_token = _CAPABILITIES.set([])
        graphs_token = _GRAPHS.set([])
        try:
            _capture_capabilities(self)
            started, cancellation = await _io(_begin, self, method, wallet)
            wallet, call_id, payload = started
            try:
                if cancellation is not None:
                    raise cancellation
                result = await original(self, *args, **kwargs)
            except BaseException as error:
                # Persist cancellation before propagating it; SDK worker threads may continue.
                await _io(_finish, wallet, call_id, payload, error=error)
                raise
            _, cancellation = await _io(_finish, wallet, call_id, payload, result=result)
            if cancellation is not None:
                raise cancellation
            return result
        finally:
            _GRAPHS.reset(graphs_token)
            _CAPABILITIES.reset(capabilities_token)
            _ACTIVE.reset(token)
    return arun


def enable(*, wallet=None, wallet_factory=None):
    """Enable once per process; existing/new owners keep their ordinary calls.

    Supply an independent wallet or a factory that resolves the current wallet.
    SDK import/version validation occurs here, never on importing agentic_wallet.
    """
    global _WALLET_FACTORY
    if wallet is not None and wallet_factory is not None:
        raise ValueError("Supply wallet or wallet_factory, not both.")
    with _LOCK:
        if _ORIGINALS:
            raise RuntimeError("Agentic Wallet instrumentation is already enabled; disable before reconfiguration.")
        if version("agentic-systems") not in {"2.1.10", "2.1.11", "2.2.0"}:
            raise RuntimeError("This adapter requires Agentic Systems 2.1.10, 2.1.11 or 2.2.0.")
        import agentic_systems as sdk
        import sys
        legacy = sys.modules.get("ada_wallet.integrations.agentic_systems")
        if legacy is not None and legacy.status()["enabled"]:
            raise RuntimeError("ada_wallet capture is still active. Remove its startup hook if installed and restart the kernel before activating agentic_wallet.")
        candidates = []
        from agentic_systems._grammar import _Compiled
        tool_type = None
        owners = (sdk.Agent, sdk.System, sdk.Environment, sdk.Eval, _Compiled)
        if version("agentic-systems") == "2.2.0":
            from agentic_systems._tools import _Tool
            tool_type = _Tool
            owners += (tool_type,)
        for cls in owners:
            methods = ('run', 'arun', 'resume', 'aresume') if cls is _Compiled else ('run', 'arun')
            for method in methods:
                original = getattr(cls, method)
                expected = (('self', 'paused', 'value') if method in {'resume', 'aresume'} else
                            ('self', 'input') if cls is tool_type else
                            ('self', 'timeout_s') if cls in (sdk.Environment, sdk.Eval) else
                            ('self', 'input', 'timeout_s'))
                parameters = inspect.signature(original).parameters
                if cls is tool_type and "context" in parameters:
                    context = parameters["context"]
                    if context.kind == inspect.Parameter.KEYWORD_ONLY and context.default is None:
                        expected += ("context",)
                if tuple(parameters) != expected:
                    raise RuntimeError(f"Unsupported SDK signature: {cls.__name__}.{method}")
                if inspect.iscoroutinefunction(original) != (method in {"arun", "aresume"}):
                    raise RuntimeError("Unexpected SDK execution protocol.")
                candidates.append((cls, method, original, cls.__dict__.get(method)))
        if wallet_factory is None:
            if wallet is None:
                raise ValueError("wallet or wallet_factory is required.")
            wallet_factory = lambda: wallet
        _WALLET_FACTORY = wallet_factory
        for cls, method, original, local in candidates:
            wrapped = _async(original, method) if inspect.iscoroutinefunction(original) else _sync(original, method)
            setattr(cls, method, wrapped)
            _ORIGINALS[(cls, method)] = (local, wrapped)
    return status()


def disable():
    """Call only when no instrumented runs are active."""
    global _WALLET_FACTORY
    with _LOCK:
        for (cls, method), (local, wrapped) in list(_ORIGINALS.items()):
            if cls.__dict__.get(method) is not wrapped:
                raise RuntimeError("Another integration changed the instrumented method.")
        for (cls, method), (local, wrapped) in reversed(list(_ORIGINALS.items())):
            if local is None:
                delattr(cls, method)
            else:
                setattr(cls, method, local)
        _ORIGINALS.clear()
        _WALLET_FACTORY = None


def status():
    return {"enabled": bool(_ORIGINALS), "sdk_version": version("agentic-systems"), "methods": len(_ORIGINALS)}
