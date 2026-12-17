"""Read side for the CLI: DynamoDB index + S3 snapshots, using the developer's AWS role."""

from __future__ import annotations

import gzip
import json
import time
from decimal import Decimal
from typing import Any

from bugtime.core import keys


def plain(value: Any) -> Any:
    """DynamoDB Decimals -> int/float, recursively."""
    if isinstance(value, Decimal):
        return int(value) if value == value.to_integral_value() else float(value)
    if isinstance(value, dict):
        return {k: plain(v) for k, v in value.items()}
    if isinstance(value, list):
        return [plain(v) for v in value]
    return value


class Store:
    def __init__(self, table_name: str, bucket: str | None = None, session: Any = None):
        import boto3

        self.session = session or boto3.Session()
        self.table = self.session.resource("dynamodb").Table(table_name)
        self.s3 = self.session.client("s3")
        self.bucket = bucket

    def get_meta(self, snapshot_id: str) -> dict | None:
        item = self.table.get_item(Key={"PK": keys.snap_pk(snapshot_id), "SK": keys.META}).get("Item")
        return plain(item) if item else None

    def get_snapshot(self, meta: dict) -> dict:
        bucket = meta.get("s3_bucket") or self.bucket
        raw = self.s3.get_object(Bucket=bucket, Key=meta["s3_key"])["Body"].read()
        data = gzip.decompress(raw) if raw[:2] == b"\x1f\x8b" else raw
        return json.loads(data)

    def _query(self, **kwargs) -> list[dict]:
        now = int(time.time())
        items = self.table.query(**kwargs).get("Items", [])
        return [plain(i) for i in items if int(i.get("expires_at", now + 1)) > now]

    def list_recent(self, service: str, env: str, limit: int = 20) -> list[dict]:
        from boto3.dynamodb.conditions import Key

        return self._query(IndexName="GSI1", KeyConditionExpression=Key("GSI1PK").eq(keys.svc_pk(service, env)),
                           ScanIndexForward=False, Limit=limit)

    def list_signatures(self, service: str, env: str, limit: int = 20) -> list[dict]:
        from boto3.dynamodb.conditions import Key

        return self._query(IndexName="GSI2",
                           KeyConditionExpression=Key("GSI2PK").eq(keys.sigs_gsi2pk(service, env)),
                           ScanIndexForward=False, Limit=limit)

    def list_for_signature(self, service: str, env: str, signature: str, limit: int = 20) -> list[dict]:
        from boto3.dynamodb.conditions import Key

        return self._query(IndexName="GSI3",
                           KeyConditionExpression=Key("GSI3PK").eq(keys.sig_gsi3pk(service, env, signature)),
                           ScanIndexForward=False, Limit=limit)

    def replay_history(self, snapshot_id: str) -> list[dict]:
        from boto3.dynamodb.conditions import Key

        return self._query(KeyConditionExpression=Key("PK").eq(keys.snap_pk(snapshot_id))
                           & Key("SK").begins_with("REPLAY#"))

    def put_replay_result(self, snapshot_id: str, result: dict, expires_at: int, user: str) -> None:
        iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        self.table.put_item(Item={
            "PK": keys.snap_pk(snapshot_id),
            "SK": keys.replay_sk(iso, user),
            "expires_at": expires_at,
            "user": user,
            **{k: v for k, v in result.items() if v is not None and not isinstance(v, float)},
        })
        status = "reproduced" if result.get("outcome") == "reproduced" else "not_reproducible"
        self.table.update_item(
            Key={"PK": keys.snap_pk(snapshot_id), "SK": keys.META},
            UpdateExpression="SET #s = :s",
            ExpressionAttributeNames={"#s": "status"},
            ExpressionAttributeValues={":s": status},
        )
