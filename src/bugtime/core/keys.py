"""DynamoDB key layout and S3 object keys. Single source of truth for indexer and CLI.

Table `bugtime` (PK, SK) + GSI1/GSI2/GSI3, TTL attribute `expires_at`.

  Snapshot meta   PK=SNAP#{id}             SK=META
                  GSI1PK=SVC#{svc}#{env}   GSI1SK=TS#{iso}#{id}       (recent crashes)
                  GSI3PK=SIG#{svc}#{env}#{sig}  GSI3SK=TS#{iso}#{id}  (snapshots of one bug)
  Signature       PK=SVC#{svc}#{env}       SK=SIG#{sig}
                  GSI2PK=SIGS#{svc}#{env}  GSI2SK={last_seen iso}      (bugs by last seen)
  Daily counter   PK=SVC#{svc}#{env}       SK=CAP#{yyyy-mm-dd}
  Replay result   PK=SNAP#{id}             SK=REPLAY#{iso}#{user}
"""

from __future__ import annotations

import re
from datetime import datetime

META = "META"


def _safe(part: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]", "-", part) or "unknown"


def snap_pk(snapshot_id: str) -> str:
    return f"SNAP#{snapshot_id}"


def svc_pk(service: str, env: str) -> str:
    return f"SVC#{service}#{env}"


def sig_sk(signature: str) -> str:
    return f"SIG#{signature}"


def sigs_gsi2pk(service: str, env: str) -> str:
    return f"SIGS#{service}#{env}"


def sig_gsi3pk(service: str, env: str, signature: str) -> str:
    return f"SIG#{service}#{env}#{signature}"


def ts_sk(iso: str, snapshot_id: str) -> str:
    return f"TS#{iso}#{snapshot_id}"


def cap_sk(date: str) -> str:
    return f"CAP#{date}"


def replay_sk(iso: str, user: str) -> str:
    return f"REPLAY#{iso}#{user}"


def s3_key(service: str, env: str, captured_at: datetime, snapshot_id: str) -> str:
    return f"snapshots/{_safe(service)}/{_safe(env)}/{captured_at:%Y/%m/%d}/{snapshot_id}.json.gz"


# Used by tests and kept in sync with infra/bugtime_stack.py
TABLE_DEFINITION = {
    "AttributeDefinitions": [
        {"AttributeName": n, "AttributeType": "S"}
        for n in ("PK", "SK", "GSI1PK", "GSI1SK", "GSI2PK", "GSI2SK", "GSI3PK", "GSI3SK")
    ],
    "KeySchema": [{"AttributeName": "PK", "KeyType": "HASH"}, {"AttributeName": "SK", "KeyType": "RANGE"}],
    "GlobalSecondaryIndexes": [
        {
            "IndexName": f"GSI{i}",
            "KeySchema": [
                {"AttributeName": f"GSI{i}PK", "KeyType": "HASH"},
                {"AttributeName": f"GSI{i}SK", "KeyType": "RANGE"},
            ],
            "Projection": {"ProjectionType": "ALL"},
        }
        for i in (1, 2, 3)
    ],
    "BillingMode": "PAY_PER_REQUEST",
}
