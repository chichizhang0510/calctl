"""Configuration defaults and path resolution for calctl."""

from __future__ import annotations

import os
from pathlib import Path

# Package metadata
APP_NAME = "calctl"
APP_VERSION = "0.2.0"

# Persistence schema
STORE_SCHEMA_VERSION = 1
DEFAULT_STORE_FILENAME = "events.json"

# Recurrence / validation limits
MAX_RECURRENCE_COUNT = 366
MAX_DURATION_MINUTES = 24 * 60
DEFAULT_WEEK_STARTS_ON = "sunday"  # sunday | monday

# Environment overrides
ENV_DATA_DIR = "CALCTL_DATA_DIR"
ENV_DATA_PATH = "CALCTL_DATA_PATH"
ENV_NO_COLOR = "NO_COLOR"
ENV_FORCE_COLOR = "FORCE_COLOR"


def default_data_dir() -> Path:
    """Return the directory that holds the event store.

    Resolution order:
      1. ``CALCTL_DATA_DIR`` environment variable
      2. ``~/.calctl``
    """
    override = os.environ.get(ENV_DATA_DIR, "").strip()
    if override:
        return Path(override).expanduser()
    return Path.home() / f".{APP_NAME}"


def default_data_path() -> Path:
    """Return the full path to the JSON event store.

    Resolution order:
      1. ``CALCTL_DATA_PATH`` environment variable (exact file)
      2. ``default_data_dir() / events.json``
    """
    override = os.environ.get(ENV_DATA_PATH, "").strip()
    if override:
        return Path(override).expanduser()
    return default_data_dir() / DEFAULT_STORE_FILENAME
