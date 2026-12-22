"""Optional bounded request reservations, stored only in the person's S3 wallet."""
import re
from copy import deepcopy
from threading import RLock
from weakref import WeakKeyDictionary, ref
from uuid import NAMESPACE_URL, uuid4, uuid5
from botocore.exceptions import ClientError
from ._reports import BudgetStatus

_CONFLICTS = {"PreconditionFailed", "412", "ConditionalRequestConflict"}
_BINDING_LOCK = RLock()
_BINDINGS = WeakKeyDictionary()
_EVENT = "before-send.bedrock-runtime"
_HOOK_ID = "agentic-wallet-request-budget"


class BudgetExceeded(RuntimeError):
    pass


class Budget:
    def __init__(self, wallet, *, name, limit, spec):
        if not isinstance(name, str) or not re.fullmatch(r"[a-z][a-z0-9_-]{0,79}", name):
            raise ValueError("A plain budget name is required.")
        if type(limit) is not int or limit < 1:
            raise ValueError("Budget limit must be positive.")
        if hasattr(wallet, "_writable") and not wallet._writable:
            from .errors import ReadOnlyError
            raise ReadOnlyError("A request budget writes reservations; use an activated/capturing wallet.")
        self._validate_scope = getattr(wallet, "_validate_scope", lambda: None)
        self._validate_scope()
        self._spec = deepcopy(spec)
        wallet = getattr(wallet, "_store", wallet)
        self.wallet, self._name, self._limit = wallet, name, limit
        self._budget_id = uuid5(NAMESPACE_URL, f"{wallet.user_uri}budget:{name}")
        payload = {"name": name, "limit": limit, "spec": spec}
        try:
            wallet.record("wallet.budget", payload, record_id=self.budget_id)
        except ClientError as error:
            if error.response.get("Error", {}).get("Code") in _CONFLICTS:
                raise ValueError("The S3 budget already exists with different settings.") from error
            raise

    @property
    def name(self) -> str:
        return self._name

    @property
    def limit(self) -> int:
        return self._limit

    @property
    def budget_id(self):
        return self._budget_id

    def _id(self, slot):
        return uuid5(self.budget_id, f"attempt:{slot}")

    def _uri(self, slot):
        return f"{self.wallet.user_uri}records/wallet.attempt/by-id/{self._id(slot)}.json"

    def used(self) -> int:
        self._validate_scope()
        existing = set(self.wallet.list_records("wallet.attempt"))
        return sum(self._uri(slot) in existing for slot in range(1, self.limit + 1))

    def remaining(self) -> int:
        """Read remaining attempts without reserving or writing anything."""
        return self.limit - self.used()

    def check_available(self, minimum: int = 1) -> None:
        """Preflight only; concurrent reservations can still consume capacity."""
        if type(minimum) is not int or minimum < 1:
            raise ValueError("minimum must be a positive integer")
        remaining = self.remaining()
        if remaining < minimum:
            raise BudgetExceeded(
                f"Presupuesto {self.name!r}: quedan {remaining} de {self.limit} intentos; "
                f"se requieren al menos {minimum}. No se ha iniciado la ejecución."
            )

    def status(self) -> BudgetStatus:
        """Return one read-only snapshot, with the wallet's usual Rich display."""
        return BudgetStatus(id=str(self.budget_id), name=self.name,
                            limit=self.limit, used=self.used())

    def __enter__(self):
        """Guard default inference routes across this process until context exit."""
        from ._transport import _enter_budget
        _enter_budget(self)
        return self

    def __exit__(self, exc_type, exc, traceback):
        from ._transport import _exit_budget
        _exit_budget(self)

    def protect(self, *, provider: str, endpoint: str | None = None):
        """Guard inference attempts for this route across SDK worker threads.

        Supports Bedrock IAM/bearer, OpenAI and Ollama HTTP transports.
        Credentials remain on the runtime; this only reserves persistent slots.
        """
        from ._transport import protect
        return protect(self, provider=provider, endpoint=endpoint)

    def reserve(self) -> str:
        self._validate_scope()
        existing = set(self.wallet.list_records("wallet.attempt"))
        reservation = str(uuid4())
        for slot in range(1, self.limit + 1):
            if self._uri(slot) in existing:
                continue
            payload = {"budget_id": str(self.budget_id), "name": self.name,
                       "slot": slot, "reservation_id": reservation}
            try:
                return self.wallet.record("wallet.attempt", payload, record_id=self._id(slot))
            except ClientError as error:
                if error.response.get("Error", {}).get("Code") not in _CONFLICTS:
                    raise
        raise BudgetExceeded(f"Request budget {self.name!r} reached its limit of {self.limit} attempts.")


# Compatibility for existing 1.2.x users; the public entry point is Wallet.budget.
RequestBudget = Budget


def _validate_session(session):
    events = getattr(session, "events", None)
    if not callable(getattr(events, "register", None)) or not callable(getattr(events, "unregister", None)):
        raise TypeError("session must be a boto3.Session with an event emitter")
    try:
        ref(session)
        hash(session)
    except TypeError as error:
        raise TypeError("session must support weak references and hashing") from error


def _get_budget(owner, *, name, limit, session, spec):
    from .errors import ConfigurationError, ReadOnlyError
    if not isinstance(name, str) or not re.fullmatch(r"[a-z][a-z0-9_-]{0,79}", name):
        raise ValueError("A plain budget name is required.")
    if not owner._writable:
        raise ReadOnlyError("Use an activated/capturing wallet to configure a budget.")
    if session is not None:
        _validate_session(session)
    spec = {} if spec is None else spec
    if not isinstance(spec, dict):
        raise TypeError("spec must be a JSON dictionary or None")
    with _BINDING_LOCK:
        binding = _BINDINGS.get(session) if session is not None else None
        if binding is not None:
            bound_owner, bound_budget = binding[0](), binding[1]()
            if bound_owner is not owner or bound_budget is None or bound_budget.name != name:
                raise ConfigurationError("This session already has a wallet budget. Detach it explicitly before changing budgets.")
        budget = owner._budgets.get(name)
        if budget is not None and budget.limit == limit and budget._spec == spec:
            # Keep the same validation rules even on a cache hit (bool is not int).
            if type(limit) is not int:
                raise ValueError("Budget limit must be positive.")
            owner._validate_scope()
        else:
            budget = Budget(owner, name=name, limit=limit, spec=spec)
            owner._budgets[name] = budget
        if session is not None and binding is None:
            lease = {"active": True}
            def reserve_attempt(request=None, **_):
                if lease["active"]:
                    budget.reserve()
                    if request is not None:
                        request._agentic_wallet_reserved = budget
                # A boto3 before-send handler must return None, not the S3 receipt.
            session.events.register(_EVENT, reserve_attempt, unique_id=_HOOK_ID)
            _BINDINGS[session] = (ref(owner), ref(budget), lease)
        return budget


def _detach_budget(owner, session):
    from .errors import ConfigurationError
    _validate_session(session)
    with _BINDING_LOCK:
        binding = _BINDINGS.get(session)
        if binding is None:
            return False
        if binding[0]() is not owner:
            raise ConfigurationError("This session's budget belongs to another wallet handle.")
        # Existing boto3 clients copied this callback at creation time. Invalidate
        # its lease as well as removing the session hook for future clients.
        session.events.unregister(_EVENT, unique_id=_HOOK_ID)
        binding[2]["active"] = False
        del _BINDINGS[session]
        return True
