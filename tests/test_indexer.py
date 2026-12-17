import gzip
import json

import pytest
from conftest import BUCKET, FakeContext, apigw_v2_event

from bugtime.capture import Capturer, capture
from bugtime.core import keys
from bugtime.core.config import Config
from bugtime.indexer import handler as indexer


def crash(event, context):
    return json.loads(event["body"])["shipping_address"]


def capture_one(dedupe=0):
    cfg = Config(service="orders-api", env="test", bucket=BUCKET, salt="s", dedupe_window_seconds=dedupe)
    cap = Capturer(cfg, environ={})
    with pytest.raises(KeyError):
        capture(crash, capturer=cap)(apigw_v2_event(json.dumps({"email": "a.b@gmail.com"})), FakeContext())


def sqs_event(keys_):
    return {"Records": [
        {"messageId": f"m{i}", "body": json.dumps({"Records": [
            {"s3": {"bucket": {"name": BUCKET}, "object": {"key": k}}}]})}
        for i, k in enumerate(keys_)
    ]}


def object_keys(aws, prefix=""):
    return [o["Key"] for o in aws["s3"].list_objects_v2(Bucket=BUCKET, Prefix=prefix).get("Contents", [])]


def test_indexes_snapshot_and_signature(aws):
    capture_one()
    key = object_keys(aws)[0]
    assert indexer.handler(sqs_event([key]), None) == {"batchItemFailures": []}

    snap_id = key.rsplit("/", 1)[1].split(".")[0]
    meta = aws["table"].get_item(Key={"PK": keys.snap_pk(snap_id), "SK": keys.META})["Item"]
    assert meta["error_type"] == "KeyError" and meta["s3_key"] == key and meta["status"] == "new"
    sig = aws["table"].get_item(Key={"PK": keys.svc_pk("orders-api", "test"),
                                     "SK": keys.sig_sk(meta["signature"])})["Item"]
    assert sig["state"] == "open" and int(sig["count_total"]) == 1 and sig["latest_snapshot_id"] == snap_id


def test_dedupe_window_drops_second_snapshot(aws):
    import time

    capture_one()
    time.sleep(0.01)
    capture_one()  # fresh Capturer -> no in-process dedupe; indexer must dedupe
    first, second = sorted(object_keys(aws))
    indexer.handler(sqs_event([first]), None)
    indexer.handler(sqs_event([second]), None)
    assert object_keys(aws) == [first]
    meta = aws["table"].get_item(Key={"PK": keys.snap_pk(first.rsplit("/", 1)[1][:26]), "SK": keys.META})["Item"]
    sig = aws["table"].get_item(Key={"PK": keys.svc_pk("orders-api", "test"),
                                     "SK": keys.sig_sk(meta["signature"])})["Item"]
    assert int(sig["count_total"]) == 2 and int(sig["count_captured"]) == 1


def test_quarantines_snapshot_with_leftover_pii(aws):
    capture_one()
    key = object_keys(aws)[0]
    snap = json.loads(gzip.decompress(aws["s3"].get_object(Bucket=BUCKET, Key=key)["Body"].read()))
    snap["request"]["event"]["headers"]["x-debug"] = "priya.sharma@gmail.com"  # simulate a redaction bug
    aws["s3"].put_object(Bucket=BUCKET, Key=key, Body=gzip.compress(json.dumps(snap).encode()))

    indexer.handler(sqs_event([key]), None)
    assert object_keys(aws, "snapshots/") == []
    assert object_keys(aws, "quarantine/") == ["quarantine/" + key]


def test_invalid_snapshot_moved(aws):
    aws["s3"].put_object(Bucket=BUCKET, Key="snapshots/x/y/bad.json.gz", Body=b"not json")
    indexer.handler(sqs_event(["snapshots/x/y/bad.json.gz"]), None)
    assert object_keys(aws, "invalid/") == ["invalid/snapshots/x/y/bad.json.gz"]


def test_failure_reported_per_message(aws):
    result = indexer.handler(sqs_event(["snapshots/missing.json.gz"]), None)
    assert result == {"batchItemFailures": [{"itemIdentifier": "m0"}]}


def test_cli_store_reads_index(aws):
    import boto3

    from bugtime.cli.store import Store

    capture_one()
    key = object_keys(aws)[0]
    indexer.handler(sqs_event([key]), None)
    store = Store("bugtime-test", BUCKET, session=boto3.Session())
    recent = store.list_recent("orders-api", "test")
    assert len(recent) == 1
    snap = store.get_snapshot(recent[0])
    assert snap["snapshot_id"] == recent[0]["snapshot_id"]
    assert store.list_signatures("orders-api", "test")[0]["count_total"] == 1

    store.put_replay_result(snap["snapshot_id"], {"outcome": "reproduced", "likely_causes": []},
                            snap["expires_at"], "dev1")
    assert store.replay_history(snap["snapshot_id"])[0]["outcome"] == "reproduced"
    assert store.get_meta(snap["snapshot_id"])["status"] == "reproduced"
