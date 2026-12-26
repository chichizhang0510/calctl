"""Typed errors and stable CLI exit codes for calctl."""

from __future__ import annotations


class CalctlError(Exception):
    """Base error for all calctl failures.

    Attributes:
        exit_code: Process exit code used by the CLI.
    """

    exit_code = 1


class InvalidInputError(CalctlError):
    """User-supplied arguments failed validation."""

    exit_code = 2


class NotFoundError(CalctlError):
    """Requested event or resource does not exist."""

    exit_code = 3


class StorageError(CalctlError):
    """Persistence layer failure (I/O, corruption, permissions)."""

    exit_code = 1


class ConflictError(CalctlError):
    """Scheduling conflict with one or more existing events."""

    exit_code = 4
