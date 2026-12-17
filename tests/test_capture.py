import gzip
import json
import time

import pytest
from conftest import BUCKET, FakeContext, apigw_v2_event

from bugtime.capture import Capturer, capture
from bugtime.capture.events import describe_event, normalize_path
from bugtime.core.config import Config, load_config
from bugtime.core.schema import validate_snapshot
from bugtime.core.signature import compute_signature


class MemoryUploader:
    def __init__(self, fail=False):
        self.objects = {}
        self.fail = fail

    def put(self, key, body, tags):
        if self.fail:
            raise ConnectionError("s3 down")
        self.objects[key] = (json.loads(gzip.decompress(body)), tags)


def make(**overrides):
    cfg = Config(service="orders-api", env="test", bucket=BUCKET, salt="s", app_version="git:abc1234",
                 safe_fields=("items[].sku",), **overrides)
    up = MemoryUploader()
    return Capturer(cfg, uploader=up, environ={"STAGE": "test", "AWS_REGION": "ap-south-1"}), up


def body():
    return json.dumps({"email": "priya.sharma@gmail.com", "items": [{"sku": "A", "qty": 1}]})


def crash(event, context):
    order = json.loads(event["body"])
    return order["shipping_address"]["city"]  # KeyError


def test_reraises_original_exception_and_uploads_valid_snapshot():
    cap, up = make()
    handler = capture(crash, capturer=cap)
    with pytest.raises(KeyError, match="shipping_address"):
        handler(apigw_v2_event(body()), FakeContext())
    assert len(up.objects) == 1
    key, (snap, tags) = next(iter(up.objects.items()))
    assert key.startswith("snapshots/orders-api/test/") and key.endswith(".json.gz")
    assert tags == {"retention": "7d", "service": "orders-api"}
    assert validate_snapshot(snap) == []
    assert snap["error"]["type"] == "KeyError"
    assert snap["error"]["frames"][-1]["fn"] == "crash"
    assert snap["request"]["route"] == "POST /orders"
    assert "priya.sharma@gmail.com" not in json.dumps(snap)
    assert snap["runtime"]["function"] == FakeContext.function_name


def test_fail_open_when_s3_down():
    cfg = Config(service="s", bucket=BUCKET, salt="s")
    cap = Capturer(cfg, uploader=MemoryUploader(fail=True), environ={})
    handler = capture(crash, capturer=cap)
    with pytest.raises(KeyError):  # the app's own error, not ConnectionError
        handler(apigw_v2_event(body()), FakeContext())


def test_normal_requests_untouched_and_fast():
    cap, up = make()

    @capture(capturer=cap)
    def ok(event, context):
        return {"statusCode": 200, "body": "ok"}

    event = apigw_v2_event(body())
    start = time.perf_counter()
    for _ in range(2000):
        ok(event, FakeContext())
    per_call_ms = (time.perf_counter() - start) * 1000 / 2000
    assert up.objects == {}
    assert per_call_ms < 0.5, f"overhead {per_call_ms:.3f} ms per normal request"


def test_handled_5xx_captured():
    cap, up = make()

    @capture(capturer=cap)
    def handled(event, context):
        return {"statusCode": 503, "body": "upstream down"}

    assert handled(apigw_v2_event(body()), FakeContext())["statusCode"] == 503
    snap = next(iter(up.objects.values()))[0]
    assert snap["error"]["type"] == "HTTP503" and snap["error"]["handled_status"] == 503


def test_sampling_dedupe_and_low_time():
    cap, up = make(sample_rate=0.0)
    with pytest.raises(KeyError):
        capture(crash, capturer=cap)(apigw_v2_event(body()), FakeContext())
    assert up.objects == {}

    cap, up = make()
    h = capture(crash, capturer=cap)
    for _ in range(3):
        with pytest.raises(KeyError):
            h(apigw_v2_event(body()), FakeContext())
    assert len(up.objects) == 1  # same signature within window

    cap, up = make()
    with pytest.raises(KeyError):
        capture(crash, capturer=cap)(apigw_v2_event(body()), FakeContext(remaining_ms=500))
    assert up.objects == {}


def test_oversize_body_truncated():
    cap, up = make(max_snapshot_bytes=4000)
    big = json.dumps({"blob": "x" * 20000})
    with pytest.raises(KeyError):
        capture(crash, capturer=cap)(apigw_v2_event(big), FakeContext())
    snap = next(iter(up.objects.values()))[0]
    assert snap["request"]["truncated"] is True and snap["request"]["event"]["body"] == ""


def test_replay_mode_prints_marker_and_does_not_upload(capsys):
    cfg = Config(service="s", mode="replay", bucket=BUCKET)
    up = MemoryUploader()
    cap = Capturer(cfg, uploader=up, environ={})
    with pytest.raises(KeyError):
        capture(crash, capturer=cap)(apigw_v2_event(body()), FakeContext())
    out = capsys.readouterr().out
    assert "BUGTIME_REPLAY_RESULT" in out and up.objects == {}
    marker = json.loads(out.split("BUGTIME_REPLAY_RESULT", 1)[1].strip().splitlines()[0])
    assert marker["error_type"] == "KeyError"


def test_signature_stable_across_line_changes():
    a = compute_signature("KeyError", "POST /orders", [{"file": "app.py", "fn": "f", "line": 10}])
    b = compute_signature("KeyError", "POST /orders", [{"file": "app.py", "fn": "f", "line": 99}])
    c = compute_signature("KeyError", "POST /users", [{"file": "app.py", "fn": "f", "line": 10}])
    assert a == b != c


def test_event_shapes():
    assert describe_event(apigw_v2_event(""))["route"] == "POST /orders"
    v1 = {"httpMethod": "GET", "resource": "/users/{id}", "path": "/users/42", "requestContext": {}}
    assert describe_event(v1) == {"event_type": "apigw_v1", "method": "GET", "route": "GET /users/{id}"}
    alb = {"httpMethod": "GET", "path": "/users/42", "requestContext": {"elb": {}}}
    assert describe_event(alb)["route"] == "GET /users/{id}"
    assert normalize_path("/a/priya@x.com/b/9f1c2e3d4b5a69788776") == "/a/{id}/b/{id}"


def test_config_file_and_env_overrides(tmp_path):
    (tmp_path / "bugtime.toml").write_text(
        '[bugtime]\nservice = "orders"\nenv = "prod"\nretention_days = 5\n'
        '[bugtime.redaction]\nsafe_fields = ["status"]\n', encoding="utf-8")
    cfg = load_config(tmp_path / "bugtime.toml", environ={"BUGTIME_SAMPLE_RATE": "0.25", "BUGTIME_BUCKET": "b"})
    assert (cfg.service, cfg.env, cfg.retention_days, cfg.sample_rate, cfg.bucket) == ("orders", "prod", 7, 0.25, "b")
    assert cfg.safe_fields == ("status",)


def test_real_s3_upload_with_moto(aws):
    cfg = Config(service="orders-api", env="test", bucket=BUCKET, salt="s")
    cap = Capturer(cfg, environ={})
    with pytest.raises(KeyError):
        capture(crash, capturer=cap)(apigw_v2_event(body()), FakeContext())
    objs = aws["s3"].list_objects_v2(Bucket=BUCKET)["Contents"]
    assert len(objs) == 1
    tags = aws["s3"].get_object_tagging(Bucket=BUCKET, Key=objs[0]["Key"])["TagSet"]
    assert {"Key": "retention", "Value": "7d"} in tags
