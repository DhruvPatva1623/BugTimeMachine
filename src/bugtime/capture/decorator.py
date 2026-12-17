"""`@bugtime.capture` for plain Lambda handlers."""

from __future__ import annotations

import dataclasses
import functools
import threading
from typing import Any, Callable

from bugtime.capture.core import Capturer, _log
from bugtime.core.config import Config, load_config

_lock = threading.Lock()
_capturer: Capturer | None = None


def configure(config: Config | None = None, *, uploader: Any = None, **overrides: Any) -> Capturer:
    """Set the process-wide capturer explicitly (otherwise built lazily from bugtime.toml + env)."""
    global _capturer
    cfg = config or load_config()
    if overrides:
        cfg = dataclasses.replace(cfg, **overrides)
    _capturer = Capturer(cfg, uploader=uploader)
    return _capturer


def get_capturer() -> Capturer:
    global _capturer
    if _capturer is None:
        with _lock:
            if _capturer is None:
                try:
                    _capturer = Capturer(load_config())
                except Exception as e:  # noqa: BLE001 - bad config must not break the app
                    _log({"bugtime": "internal_error", "where": "config", "error": type(e).__name__})
                    _capturer = Capturer(Config(enabled=False))
    return _capturer


def capture(handler: Callable | None = None, *, capturer: Capturer | None = None):
    """Decorate a Lambda handler. Usable as `@capture` or `@capture(capturer=...)`."""

    def decorate(fn: Callable) -> Callable:
        @functools.wraps(fn)
        def wrapper(event, context=None, *args, **kwargs):
            try:
                response = fn(event, context, *args, **kwargs)
            except Exception as exc:
                (capturer or get_capturer()).on_exception(event, context, exc)
                raise  # the original exception, unchanged
            (capturer or get_capturer()).on_response(event, context, response)
            return response

        return wrapper

    return decorate(handler) if handler is not None else decorate
