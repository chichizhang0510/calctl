"""Minimal ANSI color helper for TTY-aware CLI output."""

from __future__ import annotations

import os
import sys

from .config import ENV_FORCE_COLOR, ENV_NO_COLOR


class Color:
    """Wrap text in ANSI codes when color is enabled and the stream is a TTY."""

    def __init__(self, enabled: bool, *, stream: str = "stdout"):
        target = sys.stderr if stream == "stderr" else sys.stdout
        is_tty = target.isatty()
        env_no_color = bool(os.environ.get(ENV_NO_COLOR))
        env_force = bool(os.environ.get(ENV_FORCE_COLOR))
        self.enabled = bool(enabled) and not env_no_color and (is_tty or env_force)

    def _wrap(self, text: str, code: str) -> str:
        if not self.enabled:
            return text
        return f"\033[{code}m{text}\033[0m"

    def green(self, text: str) -> str:
        return self._wrap(text, "32")

    def red(self, text: str) -> str:
        return self._wrap(text, "31")

    def yellow(self, text: str) -> str:
        return self._wrap(text, "33")

    def bold(self, text: str) -> str:
        return self._wrap(text, "1")
