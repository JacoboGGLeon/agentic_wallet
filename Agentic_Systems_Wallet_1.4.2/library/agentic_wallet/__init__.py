"""Native wallet for Agentic Systems, persisted in S3 by ADA person/domain/Space."""
from ._api import Wallet, Identity, RecordReceipt, activate, open, capture, configure
from ._storage import IdentityError, WalletRecord
from ._reports import History, Execution, ExecutionSummary, Usage
from .errors import (ConfigurationError, ScopeChangedError, CaptureError, ReadOnlyError,
                     RecordingError, NotFoundError)

__version__ = "1.2.2"
__all__ = ["activate", "open", "capture", "configure", "Wallet", "Identity", "RecordReceipt",
           "History", "Execution", "ExecutionSummary", "Usage", "WalletRecord", "IdentityError",
           "ConfigurationError", "ScopeChangedError", "CaptureError", "ReadOnlyError",
           "RecordingError", "NotFoundError"]
