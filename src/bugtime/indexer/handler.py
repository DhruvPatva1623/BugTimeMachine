"""Indexer Lambda.

Trigger: S3 ObjectCreated on snapshots/ -> SQS -> this function (batch, partial failures).

Per snapshot:
  1. download + gunzip + validate schema          (bad  -> invalid/,    1-day expiry)
  2. second-pass personal-data scan               (hit  -> quarantine/, alert privacy)
  3. daily cap per service/env                    (over -> delete)
  4. dedupe per signature within window           (dup  -> delete, count only)
  5. upsert signature group + put snapshot meta in DynamoDB
  6. SNS alert with snapshot ID when a signature is new or regressed

Env: BUGTIME_TABLE, BUGTIME_TOPIC_ARN (optional).
"""

from __future__ import annotations

import gzip
import json
import os
import time
import urllib.parse
from datetime import datetime
from typing import Any

import boto3
from botocore.exceptions import ClientError

from bugtime.core import keys
from bugtime.core.rescan import rescan
from bugtime.core.schema import validate_snapshot

_clients: dict[str, Any] = {}


def reset_clients() -> None:
    """Tests: drop cached clients so a fresh moto mock is picked up."""
    _clients.clear()


def _client(name: str):
    if name not in _clients:
        _clients[name] = boto3.client(name)
    return _clients[name]


def _table():
    if "table" not in _clients:
        _clients["table"] = boto3.resource("dynamodb").Table(os.environ["BUGTIME_TABLE"])
    return _clients["table"]


def _log(payload: dict) -> None:
    print(json.dumps(payload, default=str), flush=True)


def _metric(name: str, service: str = "unknown", **extra: Any) -> None:
    _log({
        "_aws": {
            "Timestamp": int(time.time() * 1000),
            "CloudWatchMetrics": [{
                "Namespace": "Bugtime",
                "Dimensions": [["Service"], []],
                "Metrics": [{"Name": name, "Unit": "Count"}],
            }],
        },
        "Service": service,
        name: 1,
        **extra,
    })


def _notify(subject: str, message: str) -> None:
    topic = os.environ.get("BUGTIME_TOPIC_ARN")
    if not topic:
        return
    _client("sns").publish(TopicArn=topic, Subject=subject[:100], Message=message)


def _move(bucket: str, key: str, prefix: str) -> None:
    s3 = _client("s3")
    s3.copy_object(
        Bucket=bucket,
        Key=prefix + key,
        CopySource={"Bucket": bucket, "Key": key},
        TaggingDirective="REPLACE",
        Tagging="retention=1d",
    )
    s3.delete_object(Bucket=bucket, Key=key)


def _parse_iso(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def _update(table, key: dict, set_values: dict, *, if_not_exists: tuple[str, ...] = (),
            add: dict | None = None, condition: str | None = None,
            cond_names: dict | None = None, cond_values: dict | None = None,
            return_values: str = "NONE") -> dict:
    """UpdateItem with every attribute name behind a placeholder (avoids reserved words)."""
    names: dict[str, str] = dict(cond_names or {})
    values: dict[str, Any] = dict(cond_values or {})
    sets = []
    for i, (attr, val) in enumerate(set_values.items()):
        names[f"#s{i}"] = attr
        values[f":s{i}"] = val
        sets.append(f"#s{i} = if_not_exists(#s{i}, :s{i})" if attr in if_not_exists else f"#s{i} = :s{i}")
    expr = "SET " + ", ".join(sets)
    if add:
        parts = []
        for j, (attr, val) in enumerate(add.items()):
            names[f"#a{j}"] = attr
            values[f":a{j}"] = val
            parts.append(f"#a{j} :a{j}")
        expr += " ADD " + ", ".join(parts)
    kwargs: dict[str, Any] = {
        "Key": key,
        "UpdateExpression": expr,
        "ExpressionAttributeNames": names,
        "ExpressionAttributeValues": values,
        "ReturnValues": return_values,
    }
    if condition:
        kwargs["ConditionExpression"] = condition
    return table.update_item(**kwargs)


def process_object(bucket: str, key: str) -> str:
    if not key.startswith("snapshots/"):
        return "ignored"
    s3 = _client("s3")
    raw = s3.get_object(Bucket=bucket, Key=key)["Body"].read()

    try:
        data = gzip.decompress(raw) if raw[:2] == b"\x1f\x8b" else raw
        snap = json.loads(data)
    except (ValueError, OSError):
        _move(bucket, key, "invalid/")
        _metric("SnapshotsInvalid")
        return "invalid"

    errors = validate_snapshot(snap)
    if errors:
        _move(bucket, key, "invalid/")
        _metric("SnapshotsInvalid", str(snap.get("service", "unknown")) if isinstance(snap, dict) else "unknown")
        _log({"bugtime": "invalid_snapshot", "key": key, "errors": errors})
        return "invalid"

    service, env, sig, snap_id = snap["service"], snap["env"], snap["signature"], snap["snapshot_id"]

    findings = rescan(snap)
    if findings:
        _move(bucket, key, "quarantine/")
        _metric("PiiQuarantined", service)
        _notify(
            f"[bugtime] PII quarantined: {service}/{env}",
            "A stored snapshot still matched personal-data patterns and was quarantined.\n"
            f"Snapshot: {snap_id}\nPaths: {json.dumps(findings)}\n"
            "Action: add a redaction rule (bugtime.toml) and check the capture library version.",
        )
        return "quarantined"

    now = int(time.time())
    if snap["expires_at"] <= now:
        s3.delete_object(Bucket=bucket, Key=key)
        return "expired"

    table = _table()
    pk = keys.svc_pk(service, env)
    limits = snap.get("limits") or {}
    daily_cap = int(limits.get("daily_cap", 1000))
    window = int(limits.get("dedupe_window_seconds", 300))
    captured_at = snap["captured_at"]
    captured_ts = int(_parse_iso(captured_at).timestamp())

    # 3. daily cap
    counter = _update(
        table, {"PK": pk, "SK": keys.cap_sk(captured_at[:10])},
        {"expires_at": now + 2 * 86400}, if_not_exists=("expires_at",),
        add={"count": 1}, return_values="UPDATED_NEW",
    )
    if int(counter["Attributes"]["count"]) > daily_cap:
        s3.delete_object(Bucket=bucket, Key=key)
        _metric("SnapshotsDropped", service, Reason="daily_cap")
        return "capped"

    # 4 + 5. signature group, conditional on the dedupe window
    error = snap["error"]
    route = snap["request"].get("route") or ""
    frames = error.get("frames") or []
    top = frames[-1] if frames else None
    sig_key = {"PK": pk, "SK": keys.sig_sk(sig)}
    try:
        old = _update(
            table, sig_key,
            {
                "last_captured_at": captured_ts,
                "last_seen": captured_at,
                "latest_snapshot_id": snap_id,
                "signature": sig,
                "service": service,
                "env": env,
                "error_type": error["type"],
                "route": route,
                "top_frame": f"{top['file']}:{top['fn']}:{top['line']}" if top else "",
                "first_seen": captured_at,
                "state": "open",
                "expires_at": snap["expires_at"],
                "GSI2PK": keys.sigs_gsi2pk(service, env),
                "GSI2SK": captured_at,
            },
            if_not_exists=("first_seen", "state"),
            add={"count_total": 1, "count_captured": 1},
            condition="attribute_not_exists(#lc) OR #lc < :cutoff",
            cond_names={"#lc": "last_captured_at"},
            cond_values={":cutoff": captured_ts - window},
            return_values="ALL_OLD",
        ).get("Attributes", {})
    except ClientError as e:
        if e.response.get("Error", {}).get("Code") != "ConditionalCheckFailedException":
            raise
        _update(table, sig_key, {"last_seen": captured_at}, add={"count_total": 1})
        s3.delete_object(Bucket=bucket, Key=key)
        _metric("SnapshotsDropped", service, Reason="dedupe")
        return "deduped"

    is_new = not old
    regressed = old.get("state") == "resolved"
    if regressed:
        _update(table, sig_key, {"state": "regressed"})

    iso_ts = keys.ts_sk(captured_at, snap_id)
    table.put_item(Item={
        "PK": keys.snap_pk(snap_id),
        "SK": keys.META,
        "snapshot_id": snap_id,
        "service": service,
        "env": env,
        "signature": sig,
        "route": route,
        "error_type": error["type"],
        "app_version": snap["app"].get("version", "unknown"),
        "arch": snap["runtime"].get("arch") or "unknown",
        "function": snap["runtime"].get("function") or "unknown",
        "s3_bucket": bucket,
        "s3_key": key,
        "size_bytes": len(raw),
        "redaction_counts": {k: int(v) for k, v in (snap["redaction"].get("counts") or {}).items()},
        "status": "new",
        "captured_at": captured_at,
        "expires_at": snap["expires_at"],
        "GSI1PK": pk,
        "GSI1SK": iso_ts,
        "GSI3PK": keys.sig_gsi3pk(service, env, sig),
        "GSI3SK": iso_ts,
    })
    _metric("SnapshotsIndexed", service)

    # 6. alert
    if is_new or regressed:
        _metric("NewSignatures", service)
        label = "New crash" if is_new else "Regressed crash"
        _notify(
            f"[bugtime] {label}: {error['type']} in {service}/{env}",
            "\n".join([
                f"{label} in {service} ({env})",
                f"Error:     {error['type']}",
                f"Route:     {route}",
                f"Where:     {top['file']}:{top['fn']}:{top['line']}" if top else "Where:     (no in-app frame)",
                f"Snapshot:  {snap_id}",
                "",
                f"Reproduce: bugtime replay {snap_id}",
            ]),
        )
    return "indexed"


def handler(event: dict, context: Any) -> dict:
    failures = []
    for record in event.get("Records", []):
        try:
            body = json.loads(record["body"])
            if body.get("Event") == "s3:TestEvent":
                continue
            for s3rec in body.get("Records", []):
                bucket = s3rec["s3"]["bucket"]["name"]
                key = urllib.parse.unquote_plus(s3rec["s3"]["object"]["key"])
                outcome = process_object(bucket, key)
                _log({"bugtime": "indexed", "key": key, "outcome": outcome})
        except Exception as e:  # noqa: BLE001 - report and let SQS retry this message
            _log({"bugtime": "indexer_error", "error": type(e).__name__, "detail": str(e)[:300]})
            failures.append({"itemIdentifier": record.get("messageId")})
    return {"batchItemFailures": failures}
