"""End-to-end, offline: capture each planted bug, then replay the *redacted* event and
check the same crash happens (same signature). This is the PRD's reproduce-rate metric."""

import gzip
import importlib.util
import json
from pathlib import Path

import pytest
from conftest import FakeContext, apigw_v2_event

import bugtime
from bugtime.core.config import Config

APP = Path(__file__).resolve().parents[1] / "examples" / "sample-app" / "src" / "app.py"


class MemoryUploader:
    def __init__(self):
        self.snaps = []

    def put(self, key, body, tags):
        self.snaps.append(json.loads(gzip.decompress(body)))


@pytest.fixture(scope="module")
def app():
    spec = importlib.util.spec_from_file_location("sample_app", APP)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


CASES = [
    ("POST /orders", "/orders", "",
     {"customer": {"name": "Priya Sharma", "email": "priya.sharma@gmail.com"},
      "items": [{"sku": "SKU-1", "price": 499, "qty": 2}], "pickup": True}, KeyError),
    ("POST /users", "/users", "",
     {"name": "Rahul Verma", "email": "rahul@example.org", "phone": "+91 98765 43210"}, ValueError),
    ("GET /discount", "/discount", "qty=0", None, ZeroDivisionError),
]


@pytest.mark.parametrize("route,path,query,body,exc", CASES, ids=[c[0] for c in CASES])
def test_capture_then_replay_reproduces(app, capsys, route, path, query, body, exc):
    up = MemoryUploader()
    bugtime.configure(Config(service="sample-orders", env="demo", bucket="b", salt="s",
                             safe_fields=("items[].sku",)), uploader=up)
    event = apigw_v2_event(json.dumps(body) if body else "", route=route, path=path, query=query)
    with pytest.raises(exc):
        app.handler(event, FakeContext())
    snap = up.snaps[0]
    for secret in ("Priya Sharma", "priya.sharma@gmail.com", "Rahul Verma", "98765 43210"):
        assert secret not in json.dumps(snap)

    # Replay the sanitized event in replay mode, like `bugtime replay` does inside SAM.
    bugtime.configure(Config(service="sample-orders", env="demo", mode="replay"))
    capsys.readouterr()
    with pytest.raises(exc):
        app.handler(snap["request"]["event"], FakeContext())
    marker = capsys.readouterr().out.split("BUGTIME_REPLAY_RESULT", 1)[1].strip().splitlines()[0]
    assert json.loads(marker)["signature"] == snap["signature"]
