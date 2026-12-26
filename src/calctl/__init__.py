"""calctl — a local command-line calendar manager."""

from .config import APP_VERSION as __version__
from .errors import (
    CalctlError,
    ConflictError,
    InvalidInputError,
    NotFoundError,
    StorageError,
)
from .models import Event

__all__ = [
    "CalctlError",
    "ConflictError",
    "Event",
    "InvalidInputError",
    "NotFoundError",
    "StorageError",
    "__version__",
]
