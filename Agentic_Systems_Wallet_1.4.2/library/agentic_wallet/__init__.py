"""Provider-independent execution capture and request budgets in S3 or local files."""
from ._api import Wallet, Identity, RecordReceipt, activate, open, capture, configure
from ._storage import IdentityError, WalletRecord
from ._reports import History, Execution, ExecutionSummary, Usage, BudgetStatus
from .budget import Budget, BudgetExceeded
from .errors import (ConfigurationError, ScopeChangedError, CaptureError, ReadOnlyError,
                     RecordingError, NotFoundError)

__version__ = "1.4.0rc1"
__all__ = ["activate", "open", "capture", "configure", "Wallet", "Identity", "RecordReceipt",
           "History", "Execution", "ExecutionSummary", "Usage", "WalletRecord", "IdentityError",
           "ConfigurationError", "ScopeChangedError", "CaptureError", "ReadOnlyError",
           "RecordingError", "NotFoundError", "BudgetExceeded", "Budget", "BudgetStatus"]
