"""The capturer: turns a failed invocation into a sanitized snapshot in S3.

Guarantees:
- Normal requests: no work besides a function call (no copy, no I/O).
- Fail open: nothing in here may raise into the host application.
- Fail closed on privacy: if redaction breaks, only metadata is sent.
- Replay mode: no upload; prints a marker line the CLI uses to compare signatures.
"""

from __future__ import annotations

import gzip
import json
import os
import platform
import random
import sys
import time
from collections import OrderedDict
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Mapping

from bugtime._version import VERSION
from bugtime.capture.events import describe_event
from bugtime.capture.uploader import S3Uploader
from bugtime.core import keys
from bugtime.core.config import Config
from bugtime.core.ids import new_ulid
from bugtime.core.redact import RULESET_VERSION, Redactor
from bugtime.core.schema import SCHEMA_VERSION
from bugtime.core.signature import compute_signature, frames_from_traceback

MIN_REMAINING_MS = 1500
REPLAY_MARKER = "BUGTIME_REPLAY_RESULT"
_MAX_RECENT = 256


def _log(payload: dict) -> None:
    print(json.dumps(payload, default=str), flush=True)


def _metric(name: str, service: str) -> None:
    """CloudWatch Embedded Metric Format: a log line that CloudWatch turns into a metric."""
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
    })


def _arch() -> str:
    m = platform.machine().lower()
    if m in ("aarch64", "arm64"):
        return "arm64"
    if m in ("x86_64", "amd64"):
        return "x86_64"
    return m


def runtime_info(context: Any, environ: Mapping[str, str]) -> dict:
    memory = getattr(context, "memory_limit_in_mb", None)
    return {
        "function": getattr(context, "function_name", None) or environ.get("AWS_LAMBDA_FUNCTION_NAME"),
        "fn_version": getattr(context, "function_version", None) or environ.get("AWS_LAMBDA_FUNCTION_VERSION"),
        "memory_mb": int(memory) if memory else None,
        "runtime": environ.get("AWS_EXECUTION_ENV") or f"python{sys.version_info.major}.{sys.version_info.minor}",
        "python": platform.python_version(),
        "arch": _arch(),
        "region": environ.get("AWS_REGION"),
    }


def _status_of(response: Any) -> int | None:
    if isinstance(response, dict):
        status = response.get("statusCode")
        if isinstance(status, int) and not isinstance(status, bool):
            return status
    return None


def _safe_str(exc: BaseException) -> str:
    try:
        return str(exc)
    except Exception:  # noqa: BLE001 - a broken __str__ must not break capture
        return "<unprintable exception>"


class Capturer:
    def __init__(
        self,
        config: Config,
        uploader: Any = None,
        environ: Mapping[str, str] | None = None,
        rand: Callable[[], float] = random.random,
        now: Callable[[], datetime] | None = None,
    ):
        self.config = config
        self._uploader = uploader
        self._environ = os.environ if environ is None else environ
        self._rand = rand
        self._now = now or (lambda: datetime.now(timezone.utc))
        self._recent: OrderedDict[str, float] = OrderedDict()
        self._salt: bytes | None = None

    # ------------------------------------------------------------------ hooks

    def on_exception(self, event: Any, context: Any, exc: BaseException) -> str | None:
        try:
            return self._capture(
                event, context,
                error_type=type(exc).__name__,
                message=_safe_str(exc),
                frames=frames_from_traceback(exc.__traceback__),
                handled_status=None,
            )
        except Exception as e:  # noqa: BLE001 - fail open
            self._internal_error(e, "on_exception")
            return None

    def on_response(self, event: Any, context: Any, response: Any) -> str | None:
        try:
            bounds = self.config.capture_on_status
            status = _status_of(response)
            if status is None or len(bounds) != 2 or not (bounds[0] <= status <= bounds[1]):
                return None
            return self._capture(
                event, context,
                error_type=f"HTTP{status}",
                message=f"handler returned status {status}",
                frames=[],
                handled_status=status,
            )
        except Exception as e:  # noqa: BLE001
            self._internal_error(e, "on_response")
            return None

    # ------------------------------------------------------------------ internals

    @property
    def uploader(self):
        if self._uploader is None:
            self._uploader = S3Uploader(self.config.bucket or "", self.config.kms_key_id)
        return self._uploader

    def _capture(self, event, context, *, error_type, message, frames, handled_status) -> str | None:
        cfg = self.config
        if not cfg.enabled:
            return None
        info = describe_event(event)
        signature = compute_signature(error_type, info["route"], frames)

        if cfg.mode == "replay":
            print(f"{REPLAY_MARKER} " + json.dumps({
                "error_type": error_type, "signature": signature, "route": info["route"],
                "frames": frames, "handled_status": handled_status,
            }), flush=True)
            return None

        if not cfg.bucket:
            return None
        if context is not None and hasattr(context, "get_remaining_time_in_millis"):
            try:
                remaining = context.get_remaining_time_in_millis()
            except Exception:  # noqa: BLE001
                remaining = None
            if remaining is not None and remaining < MIN_REMAINING_MS:
                _log({"bugtime": "skipped", "reason": "low_remaining_time"})
                return None
        if cfg.sample_rate < 1.0 and self._rand() >= cfg.sample_rate:
            return None
        if self._seen_recently(signature):
            return None

        now = self._now()
        snapshot_id = new_ulid(int(now.timestamp() * 1000))
        snapshot = self.build_snapshot(event, context, snapshot_id, now, info, signature,
                                       error_type, message, frames, handled_status)
        body = gzip.compress(json.dumps(snapshot, separators=(",", ":"), ensure_ascii=False,
                                        default=str).encode("utf-8"))
        key = keys.s3_key(cfg.service, cfg.env, now, snapshot_id)
        self.uploader.put(key, body, {"retention": f"{cfg.retention_days}d", "service": cfg.service})
        _log({"bugtime": "captured", "snapshot_id": snapshot_id, "signature": signature,
              "service": cfg.service, "env": cfg.env, "route": info["route"], "error_type": error_type})
        return snapshot_id

    def build_snapshot(self, event, context, snapshot_id, now, info, signature,
                       error_type, message, frames, handled_status) -> dict:
        cfg = self.config
        try:
            redactor = Redactor(self._get_salt(), cfg.safe_fields)
            red_event = redactor.redact_event(event)
            red_message = redactor.scrub_message(message)[:2000]
            environment = redactor.redact_env(self._environ, cfg.env_allowlist)
            manifest = redactor.manifest()
        except Exception as e:  # noqa: BLE001 - privacy: send metadata only
            self._internal_error(e, "redaction")
            red_event = {}
            red_message = "<redaction failed>"
            environment = {"values": {}, "names_only": []}
            manifest = {"ruleset_version": RULESET_VERSION, "fired": [], "counts": {},
                        "truncated": False, "error": "redaction_failed"}

        snapshot = {
            "schema_version": SCHEMA_VERSION,
            "snapshot_id": snapshot_id,
            "captured_at": now.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.")
            + f"{now.microsecond // 1000:03d}Z",
            "expires_at": int((now + timedelta(days=cfg.retention_days)).timestamp()),
            "service": cfg.service,
            "env": cfg.env,
            "signature": signature,
            "app": {"version": cfg.app_version or "unknown", "bugtime_lib": VERSION},
            "runtime": runtime_info(context, self._environ),
            "request": {
                "event_type": info["event_type"],
                "method": info["method"],
                "route": info["route"],
                "event": red_event,
                "truncated": False,
            },
            "error": {"type": error_type, "message": red_message, "frames": frames,
                      "handled_status": handled_status},
            "environment": environment,
            "limits": {"daily_cap": cfg.daily_cap, "dedupe_window_seconds": cfg.dedupe_window_seconds},
            "dependencies": [],
            "redaction": manifest,
        }
        self._enforce_size(snapshot)
        return snapshot

    def _enforce_size(self, snapshot: dict) -> None:
        limit = self.config.max_snapshot_bytes

        def size() -> int:
            return len(json.dumps(snapshot, separators=(",", ":"), default=str).encode("utf-8"))

        if size() <= limit:
            return
        event = snapshot["request"]["event"]
        if isinstance(event, dict) and event.get("body"):
            event["body"] = ""
            snapshot["request"]["truncated"] = True
            snapshot["redaction"]["truncated"] = True
        if size() > limit:
            snapshot["request"]["event"] = {}
            snapshot["request"]["truncated"] = True
            snapshot["request"]["dropped_oversize"] = True

    def _seen_recently(self, signature: str) -> bool:
        now = time.monotonic()
        last = self._recent.get(signature)
        if last is not None and now - last < self.config.dedupe_window_seconds:
            return True
        self._recent[signature] = now
        self._recent.move_to_end(signature)
        while len(self._recent) > _MAX_RECENT:
            self._recent.popitem(last=False)
        return False

    def _get_salt(self) -> bytes:
        if self._salt is not None:
            return self._salt
        cfg = self.config
        salt: bytes | None = None
        if cfg.salt:
            salt = cfg.salt.encode("utf-8")
        elif cfg.salt_secret_arn:
            try:
                import boto3
                from botocore.config import Config as BotoConfig

                sm = boto3.client("secretsmanager", config=BotoConfig(
                    connect_timeout=0.3, read_timeout=1.0, retries={"max_attempts": 2}))
                salt = sm.get_secret_value(SecretId=cfg.salt_secret_arn)["SecretString"].encode("utf-8")
            except Exception as e:  # noqa: BLE001
                self._internal_error(e, "salt")
        # No configured salt: random per container. Fakes stay consistent within a
        # snapshot, which is what replay needs.
        self._salt = salt or os.urandom(32)
        return self._salt

    def _internal_error(self, exc: BaseException, where: str) -> None:
        try:
            _log({"bugtime": "internal_error", "where": where, "error": type(exc).__name__})
            _metric("CaptureInternalError", self.config.service)
        except Exception:  # noqa: BLE001
            pass
