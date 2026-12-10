"""Optional bounded request reservations, stored only in the person's S3 wallet."""
import re
from uuid import NAMESPACE_URL, uuid4, uuid5
from botocore.exceptions import ClientError

_CONFLICTS = {"PreconditionFailed", "412", "ConditionalRequestConflict"}


class BudgetExceeded(RuntimeError):
    pass


class RequestBudget:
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
        wallet = getattr(wallet, "_store", wallet)
        self.wallet, self.name, self.limit = wallet, name, limit
        self.budget_id = uuid5(NAMESPACE_URL, f"{wallet.user_uri}budget:{name}")
        payload = {"name": name, "limit": limit, "spec": spec}
        try:
            wallet.record("wallet.budget", payload, record_id=self.budget_id)
        except ClientError as error:
            if error.response.get("Error", {}).get("Code") in _CONFLICTS:
                raise ValueError("The S3 budget already exists with different settings.") from error
            raise

    def _id(self, slot):
        return uuid5(self.budget_id, f"attempt:{slot}")

    def _uri(self, slot):
        return f"{self.wallet.user_uri}records/wallet.attempt/by-id/{self._id(slot)}.json"

    def used(self):
        self._validate_scope()
        existing = set(self.wallet.list_records("wallet.attempt"))
        return sum(self._uri(slot) in existing for slot in range(1, self.limit + 1))

    def reserve(self):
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
        raise BudgetExceeded(f"S3 request budget {self.name!r} reached its limit of {self.limit} attempts.")
