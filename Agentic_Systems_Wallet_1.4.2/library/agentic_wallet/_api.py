"""Native Agentic Systems wallet: process capture, scoped capture and snapshot queries."""
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from datetime import datetime, timezone as datetime_timezone
from pathlib import Path
from threading import RLock
from zoneinfo import ZoneInfo
import json
import os
import sysconfig

from ._storage import S3Store
from .budget import Budget
from ._reports import History, Execution, ExecutionSummary, Usage, Status, metrics, walk
from .errors import ConfigurationError, ScopeChangedError, CaptureError, ReadOnlyError, NotFoundError

_LOCK = RLock()
_PROCESS = None
_BLOCK = ContextVar("agentic_wallet_capture_scope", default=None)


def _config_path():
    return Path(os.environ.get("AGENTIC_WALLET_CONFIG", Path.home() / ".config/agentic_wallet/config.json"))


def _local_path(path):
    if not isinstance(path, (str, os.PathLike)) or not str(path).strip() or "://" in str(path):
        raise ConfigurationError("Use a nonempty local path. For S3 use s3=.")
    return Path(path).expanduser().resolve()


def _s3_destination(uri):
    from ._storage import _s3_location
    if not isinstance(uri, str) or not uri.strip():
        raise ConfigurationError("An S3 destination must be a nonempty bucket URI.")
    _s3_location(uri)
    return uri


def _settings(s3=None, timezone=None, path=None):
    if s3 is not None and path is not None:
        raise ConfigurationError("Use s3= or path=, not both.")
    config = {}
    config_path = _config_path()
    if config_path.exists():
        try:
            config = json.loads(config_path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as error:
            raise ConfigurationError(f"Cannot read wallet configuration: {config_path}") from error
    if not isinstance(config, dict):
        raise ConfigurationError("Wallet configuration must be an object")
    if path is not None:
        location = _local_path(path)
    elif s3 is not None:
        location = _s3_destination(s3)
    elif "AGENTIC_WALLET_S3" in os.environ or "s3" in config:
        location = _s3_destination(os.environ.get("AGENTIC_WALLET_S3", config.get("s3")))
    elif "AGENTIC_WALLET_PATH" in os.environ or "path" in config:
        location = _local_path(os.environ.get("AGENTIC_WALLET_PATH", config.get("path")))
    else:
        location = None
    if not location:
        # Read the recognized old prefix without rewriting data or importing the old library.
        legacy = Path(sysconfig.get_path("purelib")) / "ada_wallet_startup.json"
        if legacy.exists():
            try:
                old = json.loads(legacy.read_text(encoding="utf-8"))
                if isinstance(old, dict) and old.get("base_uri"):
                    location = _s3_destination(old["base_uri"])
            except (OSError, ValueError) as error:
                raise ConfigurationError("Invalid legacy storage configuration.") from error
    if not location:
        raise ConfigurationError("Storage is not configured. Pass s3='s3://bucket/prefix/' or path='/local/wallet', or use configure().")
    zone = timezone or config.get("timezone", "America/Mexico_City")
    try:
        ZoneInfo(zone)
    except (ValueError, KeyError, TypeError) as error:
        raise ConfigurationError(f"Invalid timezone: {zone!r}") from error
    return location, zone


def configure(*, s3=None, path=None, timezone="America/Mexico_City"):
    """Persist destination/timezone only; never persist credentials or a person's ID."""
    if (s3 is None) == (path is None):
        raise ConfigurationError("Configure exactly one of s3= or path=.")
    if s3 is not None:
        destination = {"s3": _s3_destination(s3)}
    else:
        destination = {"path": str(_local_path(path))}
    ZoneInfo(timezone)
    path = _config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    # Atomic replacement: readers never see partially written JSON.
    from uuid import uuid4
    temporary = path.with_name(path.name + "." + str(uuid4()) + ".tmp")
    temporary.write_text(json.dumps(dict(destination, timezone=timezone), indent=2), encoding="utf-8")
    temporary.replace(path)
    return path


@dataclass(frozen=True)
class Identity:
    person: str
    domain: str
    space: str
    source: str


@dataclass(frozen=True)
class RecordReceipt:
    id: str
    uri: str
    status: str = "stored"


@dataclass
class _Lease:
    wallet: object
    active: bool = True
    token: object = None


class Wallet:
    """A fixed destination. Construction alone does not start capture."""
    def __init__(self, store=None, *, writable=True, timezone=None, path=None, s3=None, session=None):
        if store is None:
            store, timezone = _destination(s3=s3, path=path, session=session, timezone=timezone)
        elif any(arg is not None for arg in (path, s3, session)):
            raise ConfigurationError("Pass a store or destination settings, never both.")
        self._store = store
        self._writable = writable
        self.timezone = timezone
        self._budgets = {}
        self._read_lock = RLock()
        self._record_cache = {}
        self._execution_events = {}
        self.identity = Identity(store.employee_id, store._domain_id, store.space_id, store.identity_source)
        self.location = store.user_uri

    def _validate_scope(self):
        person, _, domain, space = self._store.resolve_identity()
        if (person, domain, space) != (self.identity.person, self.identity.domain, self.identity.space):
            raise ScopeChangedError("Storage identity/scope changed. Open a new wallet handle; existing activity was not moved.")

    def _check_capture(self):
        if not self._writable:
            raise ReadOnlyError("A read-only wallet cannot capture executions.")
        self._validate_scope()

    def activate(self):
        """Start process-wide capture. A different active handle must stop first."""
        self._check_capture()
        return _activate(self)

    def __enter__(self):
        self._check_capture()
        with _LOCK:
            _enable()
        lease = _Lease(self)
        lease.token = _BLOCK.set(lease)
        return self

    def __exit__(self, exc_type, exc, traceback):
        lease = _BLOCK.get()
        if lease is None or lease.wallet is not self:
            raise CaptureError("Wallet contexts must exit in reverse order.")
        _BLOCK.reset(lease.token)
        lease.active = False

    def status(self):
        lease = _BLOCK.get()
        active = (_PROCESS is self) or (lease is not None and lease.wallet is self and lease.active)
        return Status({"Persona": self.identity.person, "Space": self.identity.space,
                       "Identidad": self.identity.source, "Destino S3": self.location,
                       "Modo": "lectura y escritura" if self._writable else "solo lectura",
                       "Captura": "Agentic Systems · activa" if active else "inactiva",
                       "Alcance": "proceso actual" if _PROCESS is self else "bloque" if active else "consultas"})

    def deactivate(self):
        """Stop admitting new roots for this handle; in-flight roots retain their recorder."""
        global _PROCESS
        with _LOCK:
            if _PROCESS is self:
                _PROCESS = None
            lease = _BLOCK.get()
            if lease is not None and lease.wallet is self:
                lease.active = False

    def _event(self, uri, kind=None):
        # Records are append-only. Re-list for new records, but never download
        # the same immutable evidence repeatedly within one wallet handle.
        with self._read_lock:
            record = self._record_cache.get(uri)
            if record is None:
                record = self._store.read(uri)
                self._record_cache[uri] = record
        return {'uri': uri, 'kind': kind or record.kind, 'recorded_at': record.recorded_at.isoformat(),
                'record_id': str(record.record_id), 'payload': record.payload}

    def _cache_executions(self, event):
        root = event['payload'].get('evidence') or {}
        with self._read_lock:
            self._execution_events[self._summary(event).id] = event
            for child in walk(root):
                identifier = child.get('execution_id')
                if identifier:
                    self._execution_events.setdefault(identifier, event)

    def _events(self):
        self._validate_scope()
        events = []
        for kind in ("agentic.started", "agentic.result", "agentic.exception"):
            for uri in self._store.list_records(kind):
                events.append(self._event(uri, kind))
        closed = {e["payload"].get("call_id") for e in events if e["kind"] != "agentic.started"}
        unique = {}
        children = set()
        for event in events:
            payload = event["payload"]; evidence = payload.get("evidence") or {}
            children.update(n.get("execution_id") for child in evidence.get("children") or [] for n in walk(child))
            if event["kind"] == "agentic.started" and payload.get("call_id") in closed:
                continue
            key = evidence.get("execution_id") or payload.get("call_id") or event["record_id"]
            if key not in unique or (payload.get("owner_name") and not unique[key]["payload"].get("owner_name")):
                unique[key] = event
        # A separately saved child is not an extra root when its parent evidence exists.
        events = [e for key,e in unique.items() if key not in children]
        for event in events:
            self._cache_executions(event)
        return sorted(events, key=lambda e: (
            self._time(e["payload"].get("started_at") or e["recorded_at"]).astimezone(datetime_timezone.utc),
            e["record_id"],
        ), reverse=True)

    @staticmethod
    def _summary(event):
        p = event["payload"]; ev = p.get("evidence") or {}; meta = ev.get("meta") or {}
        return ExecutionSummary(
            id=ev.get("execution_id") or p.get("call_id") or event["record_id"],
            name=p.get("owner_name") or p.get("system_name") or meta.get("name") or "sin nombre",
            kind=p.get("owner_kind") or meta.get("kind"),
            status="incomplete" if event["kind"] == "agentic.started" else p.get("status") or ev.get("status"),
            started_at=p.get("started_at") or event["recorded_at"], finished_at=p.get("finished_at"),
            source=event["uri"], **metrics(ev))

    def _time(self, value):
        if value is None:
            return None
        if isinstance(value, str):
            value = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if not isinstance(value, datetime):
            raise TypeError("Dates must be ISO strings or datetime values")
        return value.replace(tzinfo=ZoneInfo(self.timezone)) if value.tzinfo is None else value

    def _selected(self, *, name=None, status=None, since=None, until=None):
        start, end = self._time(since), self._time(until)
        if start is not None and end is not None and start >= end:
            raise ValueError("since must be earlier than until (exclusive)")
        selected = []
        for event in self._events():
            item = self._summary(event); when = self._time(item.started_at)
            if name is not None and item.name != name: continue
            if status is not None and item.status != status: continue
            if start is not None and when < start: continue
            if end is not None and when >= end: continue
            selected.append((item, event))
        return selected

    def history(self, *, limit=20, name=None, status=None, since=None, until=None):
        if type(limit) is not int or limit < 1:
            raise ValueError("limit must be a positive integer")
        return History([item for item,_ in self._selected(name=name, status=status, since=since, until=until)],
                       timezone=self.timezone, limit=limit)

    def latest(self, *, name=None, status=None):
        """Return the newest matching root by start time, including failures."""
        selected = self._selected(name=name, status=status)
        if not selected:
            return None
        summary, event = selected[0]
        return Execution(summary, event["payload"])

    def execution(self, execution_id):
        self._validate_scope()
        with self._read_lock:
            cached = self._execution_events.get(execution_id) if isinstance(execution_id, str) else None
        candidates = []
        if cached is not None:
            candidates.append(cached)
        elif isinstance(execution_id, str) and execution_id:
            from ._execution_index import locator_uri
            from botocore.exceptions import ClientError
            try:
                locator = self._store.read(locator_uri(self._store, execution_id))
                if locator.payload.get('execution_id') == execution_id:
                    event = self._event(locator.payload['record_uri'])
                    if event['kind'] == 'agentic.result':
                        candidates.append(event)
                        self._cache_executions(event)
            except (FileNotFoundError, ClientError, KeyError, ValueError, TypeError):
                # Old records need no migration or write permission. An absent,
                # denied or invalid optional locator falls back to scoped reads.
                pass
        def find(events):
            for event in events:
                if self._summary(event).id == execution_id:
                    return Execution(self._summary(event), event['payload'])
                root = event['payload'].get('evidence') or {}
                for child in walk(root):
                    if child.get('execution_id') == execution_id:
                        payload = dict(event['payload'], evidence=child,
                                       owner_name=(child.get('meta') or {}).get('name', 'participante'),
                                       owner_kind=(child.get('meta') or {}).get('kind'), status=child.get('status'))
                        return Execution(self._summary(dict(event, payload=payload)), payload)
        found = find(candidates)
        if found is not None:
            return found
        found = find(self._events())
        if found is not None:
            return found
        raise NotFoundError(f"Execution not found in this person/Space: {execution_id}")

    def usage(self, *, run_id=None, run_ids=None, since=None, until=None, group_by=None):
        if run_id is not None and run_ids is not None:
            raise ValueError("Use run_id or run_ids, not both")
        if group_by not in {None, "name", "day"}:
            raise ValueError("group_by must be 'name' or 'day'")
        if run_ids is not None and isinstance(run_ids, str):
            raise TypeError("run_ids must be a collection of execution identifiers, not a string")
        selected = self._selected(since=since, until=until)
        ids = {run_id} if run_id is not None else set(run_ids) if run_ids is not None else None
        if ids is not None:
            present = {item.id for item,_ in selected}
            missing = ids - present
            if missing:
                raise NotFoundError(f"Root executions not found within this query: {sorted(missing)}")
            selected = [(item,event) for item,event in selected if item.id in ids]
        scope = "todo mi histórico · persona/Space"
        if ids is not None:
            scope = f"selección explícita · {len(ids)} ejecuciones raíz"
        if since is not None or until is not None:
            scope += f" · [{since or 'inicio'}, {until or 'actualidad'})"
        reservations = {}
        if ids is None and since is None and until is None:
            for uri in self._store.list_records("wallet.attempt"):
                payload = self._store.read(uri).payload
                reservations[payload["name"]] = reservations.get(payload["name"], 0) + 1
        return Usage([item for item,_ in selected], scope=scope, group_by=group_by,
                     reservations=reservations, timezone=self.timezone)

    def budget(self, *, name: str, limit: int, session=None, spec: dict | None = None) -> Budget:
        """Get a persistent request budget, optionally bound to a Bedrock session.

        Repeating the same configuration reuses its handle and transport hook.
        One budget may protect several sessions; each session has one budget.
        """
        from .budget import _get_budget
        return _get_budget(self, name=name, limit=limit, session=session, spec=spec)

    def detach_budget(self, *, session) -> bool:
        """Remove this wallet's transport hook; never delete stored reservations."""
        from .budget import _detach_budget
        return _detach_budget(self, session)

    def monitor(self, *, port=8767, base_url=None):
        """Launch this library's read-only Streamlit dashboard and return its proxy link."""
        from .monitor import launch
        return launch(self, port=port, base_url=base_url)

    def record(self, *, kind, payload, source_ref=None):
        if not self._writable:
            raise ReadOnlyError("This wallet was opened read-only. Use activate() to enable writes.")
        self._validate_scope()
        uri = self._store.record(kind, payload, source_ref=source_ref)
        return RecordReceipt(id=uri.rsplit("/", 1)[-1].removesuffix(".json"), uri=uri)


def _destination(*, s3, path, session, timezone):
    location, zone = _settings(s3, timezone, path)
    if isinstance(location, Path):
        from ._local import LocalStore
        if session is not None:
            raise ConfigurationError("session= configures S3 storage; omit it for path=.")
        store = LocalStore(location)
    else:
        store = S3Store(location, session=session)
    return store, zone


def _new_wallet(*, s3=None, path=None, session=None, timezone=None, writable=False):
    return Wallet(s3=s3, path=path, session=session, timezone=timezone, writable=writable)


def open(*, s3=None, path=None, session=None, timezone=None):
    """Resolve the current ADA scope and open snapshots without enabling capture."""
    return _new_wallet(s3=s3, path=path, session=session, timezone=timezone)


def _recorder():
    lease = _BLOCK.get()
    wallet = lease.wallet if lease is not None and lease.active else None
    if lease is None:
        wallet = _PROCESS
    if wallet is not None:
        wallet._validate_scope()
        return wallet._store
    return None


def _enable():
    from .integrations.agentic_systems import status, enable
    if not status()["enabled"]:
        try:
            enable(wallet_factory=_recorder)
        except Exception as error:
            raise CaptureError(str(error)) from error


def activate(*, s3=None, path=None, session=None, timezone=None):
    """Capture supported roots in this process, including direct Tools on SDK 2.2.0."""
    wallet = _new_wallet(s3=s3, path=path, session=session, timezone=timezone, writable=True)
    return _activate(wallet, reuse=True, session=session)


def _activate(wallet, *, reuse=False, session=None):
    global _PROCESS
    with _LOCK:
        if _PROCESS is wallet:
            return wallet
        if _PROCESS is not None:
            if not reuse:
                raise ConfigurationError("Deactivate the current wallet before changing handles.")
            if _PROCESS.location != wallet.location or _PROCESS.timezone != wallet.timezone or (session is not None and session is not _PROCESS._store._session):
                raise ConfigurationError("Another wallet is already active. Deactivate it before changing configuration.")
            return _PROCESS
        _enable()
        _PROCESS = wallet
    wallet.status().show()
    return wallet


@contextmanager
def capture(*, s3=None, path=None, session=None, timezone=None):
    """Capture roots started in this context; descendants retain the root's recorder."""
    wallet = _new_wallet(s3=s3, path=path, session=session, timezone=timezone, writable=True)
    with wallet:
        yield wallet
