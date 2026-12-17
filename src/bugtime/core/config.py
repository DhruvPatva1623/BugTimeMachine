"""Configuration: `bugtime.toml` bundled with the function, overridable by env vars.

Example bugtime.toml::

    [bugtime]
    service = "orders-api"
    env = "prod"
    retention_days = 7
    sample_rate = 1.0
    env_allowlist = ["STAGE"]

    [bugtime.redaction]
    safe_fields = ["status", "query.qty", "items[].sku"]

    [bugtime.functions]      # used by the CLI: deployed function name -> SAM logical ID
    "orders-api-CreateOrder" = "CreateOrderFunction"

Env overrides: BUGTIME_ENABLED, BUGTIME_MODE (capture|replay), BUGTIME_SERVICE, BUGTIME_ENV,
BUGTIME_BUCKET, BUGTIME_KMS_KEY_ID, BUGTIME_SAMPLE_RATE, BUGTIME_RETENTION_DAYS,
BUGTIME_SALT, BUGTIME_SALT_SECRET_ARN, BUGTIME_APP_VERSION, BUGTIME_CONFIG (path).
"""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Mapping

ALLOWED_RETENTION_DAYS = (1, 3, 7, 14, 30)  # each has an S3 lifecycle rule in the stack


@dataclass(frozen=True)
class Config:
    service: str = "unknown-service"
    env: str = "dev"
    enabled: bool = True
    mode: str = "capture"  # "capture" in AWS, "replay" when run by `bugtime replay`
    bucket: str | None = None
    kms_key_id: str | None = None
    retention_days: int = 7
    sample_rate: float = 1.0
    max_snapshot_bytes: int = 262_144
    dedupe_window_seconds: int = 300
    daily_cap: int = 1000
    capture_on_status: tuple[int, ...] = (500, 599)
    env_allowlist: tuple[str, ...] = ()
    safe_fields: tuple[str, ...] = ()
    salt: str | None = None
    salt_secret_arn: str | None = None
    app_version: str | None = None
    functions: dict[str, str] = field(default_factory=dict)


def round_retention(days: int) -> int:
    for allowed in ALLOWED_RETENTION_DAYS:
        if days <= allowed:
            return allowed
    return ALLOWED_RETENTION_DAYS[-1]


def find_config_file(environ: Mapping[str, str] | None = None, start: Path | None = None) -> Path | None:
    environ = os.environ if environ is None else environ
    explicit = environ.get("BUGTIME_CONFIG")
    if explicit:
        return Path(explicit)
    candidates = []
    if environ.get("LAMBDA_TASK_ROOT"):
        candidates.append(Path(environ["LAMBDA_TASK_ROOT"]) / "bugtime.toml")
    candidates.append((start or Path.cwd()) / "bugtime.toml")
    for c in candidates:
        if c.is_file():
            return c
    return None


def _bool(v: str) -> bool:
    return v.strip().lower() in ("1", "true", "yes", "on")


def load_config(path: str | Path | None = None, environ: Mapping[str, str] | None = None) -> Config:
    environ = os.environ if environ is None else environ
    file = Path(path) if path else find_config_file(environ)
    data: dict = {}
    if file and file.is_file():
        with open(file, "rb") as fh:
            data = tomllib.load(fh).get("bugtime", {})

    redaction = data.get("redaction", {})
    status = data.get("capture_on_status", [500, 599])
    values: dict = {
        "service": data.get("service", Config.service),
        "env": data.get("env", Config.env),
        "enabled": bool(data.get("enabled", True)),
        "mode": data.get("mode", "capture"),
        "bucket": data.get("bucket"),
        "kms_key_id": data.get("kms_key_id"),
        "retention_days": int(data.get("retention_days", 7)),
        "sample_rate": float(data.get("sample_rate", 1.0)),
        "max_snapshot_bytes": int(data.get("max_snapshot_bytes", Config.max_snapshot_bytes)),
        "dedupe_window_seconds": int(data.get("dedupe_window_seconds", Config.dedupe_window_seconds)),
        "daily_cap": int(data.get("daily_cap", Config.daily_cap)),
        "capture_on_status": tuple(int(x) for x in status) if status else (),
        "env_allowlist": tuple(data.get("env_allowlist", ())),
        "safe_fields": tuple(redaction.get("safe_fields", ())),
        "app_version": data.get("app_version"),
        "functions": dict(data.get("functions", {})),
    }

    env_map = {
        "BUGTIME_SERVICE": ("service", str),
        "BUGTIME_ENV": ("env", str),
        "BUGTIME_ENABLED": ("enabled", _bool),
        "BUGTIME_MODE": ("mode", str),
        "BUGTIME_BUCKET": ("bucket", str),
        "BUGTIME_KMS_KEY_ID": ("kms_key_id", str),
        "BUGTIME_SAMPLE_RATE": ("sample_rate", float),
        "BUGTIME_RETENTION_DAYS": ("retention_days", int),
        "BUGTIME_SALT": ("salt", str),
        "BUGTIME_SALT_SECRET_ARN": ("salt_secret_arn", str),
        "BUGTIME_APP_VERSION": ("app_version", str),
    }
    for name, (attr, conv) in env_map.items():
        raw = environ.get(name)
        if raw not in (None, ""):
            values[attr] = conv(raw)

    values["retention_days"] = round_retention(values["retention_days"])
    values["sample_rate"] = min(max(values["sample_rate"], 0.0), 1.0)
    if values["mode"] not in ("capture", "replay"):
        values["mode"] = "capture"
    return Config(**values)
