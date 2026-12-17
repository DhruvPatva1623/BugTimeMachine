"""Helpers to turn a snapshot into a regression test (`bugtime test add`).

    from bugtime.testing import load_event, invoke
    from app import handler

    def test_snapshot():
        invoke(handler, load_event("tests/bugtime/01J....json"))   # must not raise once fixed
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable


class FakeContext:
    function_name = "bugtime-replay"
    function_version = "$LATEST"
    memory_limit_in_mb = 512
    aws_request_id = "bugtime-replay"
    invoked_function_arn = "arn:aws:lambda:local:000000000000:function:bugtime-replay"

    def get_remaining_time_in_millis(self) -> int:
        return 30_000


def load_snapshot(path: str | Path) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def load_event(path: str | Path) -> Any:
    return load_snapshot(path)["request"]["event"]


def invoke(handler: Callable, event: Any, context: Any = None) -> Any:
    return handler(event, context or FakeContext())
