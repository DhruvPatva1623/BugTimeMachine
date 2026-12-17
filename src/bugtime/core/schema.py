"""Snapshot format v1: build helpers and a dependency-free validator.

Shared by the capture library (writer), the indexer and the CLI (readers).
"""

from __future__ import annotations

import re

from bugtime.core.ids import is_ulid

SCHEMA_VERSION = 1

_REQUIRED: dict[str, type | tuple[type, ...]] = {
    "schema_version": int,
    "snapshot_id": str,
    "captured_at": str,
    "expires_at": int,
    "service": str,
    "env": str,
    "signature": str,
    "app": dict,
    "runtime": dict,
    "request": dict,
    "error": dict,
    "environment": dict,
    "limits": dict,
    "dependencies": list,
    "redaction": dict,
}
_SIG_RE = re.compile(r"^[0-9a-f]{16}$")
_ISO_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?Z$")


def validate_snapshot(snap: object) -> list[str]:
    """Empty list when valid, else human-readable problems (no values echoed)."""
    if not isinstance(snap, dict):
        return ["snapshot is not an object"]
    errors: list[str] = []
    for key, typ in _REQUIRED.items():
        if key not in snap:
            errors.append(f"missing field: {key}")
        elif not isinstance(snap[key], typ) or (typ is int and isinstance(snap[key], bool)):
            errors.append(f"wrong type for field: {key}")
    if errors:
        return errors
    if snap["schema_version"] != SCHEMA_VERSION:
        errors.append(f"unsupported schema_version: {snap['schema_version']}")
    if not is_ulid(snap["snapshot_id"]):
        errors.append("snapshot_id is not a ULID")
    if not _SIG_RE.match(snap["signature"]):
        errors.append("signature is not 16 hex chars")
    if not _ISO_RE.match(snap["captured_at"]):
        errors.append("captured_at is not ISO-8601 UTC")
    if not isinstance(snap["request"].get("event"), (dict, list, str, type(None))):
        errors.append("request.event has wrong type")
    if not isinstance(snap["error"].get("type"), str):
        errors.append("error.type missing")
    if not isinstance(snap["error"].get("frames", []), list):
        errors.append("error.frames is not a list")
    if not isinstance(snap["redaction"].get("fired", []), list):
        errors.append("redaction.fired is not a list")
    return errors
