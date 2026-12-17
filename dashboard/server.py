#!/usr/bin/env python3
"""Local server for the Bug Time Machine dashboard.

Serves the zero-dependency static UI and a small in-memory demo API built from
`mock/snapshots.json` (captured with the real bugtime library). Swap the API
handlers for API Gateway + Lambda later; the JSON shapes stay the same.

    uv run python dashboard/server.py            # http://localhost:5173
    uv run python dashboard/server.py --port 8080
"""

from __future__ import annotations

import argparse
import json
import mimetypes
import re
import threading
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

DASH = Path(__file__).resolve().parent
DATA_PATH = DASH / "mock" / "snapshots.json"

OUTCOME_LABELS = {
    "reproduced": "Reproduced",
    "different_error": "Different error",
    "no_error": "No error",
    "setup_failed": "Setup failed",
}
OUTCOME_TONES = {"reproduced": "mint", "different_error": "amber", "no_error": "muted", "setup_failed": "coral"}


def parse_iso(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def iso(dt: datetime) -> str:
    dt = dt.astimezone(timezone.utc)
    return dt.strftime("%Y-%m-%dT%H:%M:%S.") + f"{dt.microsecond // 1000:03d}Z"


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class DemoStore:
    """In-memory index built from the generated snapshot fixture."""

    def __init__(self, data: dict):
        self.lock = threading.RLock()
        self.lib_version = data.get("bugtime_lib", "0.0.0")
        raw = data["snapshots"]
        newest = max(parse_iso(item["snapshot"]["captured_at"]) for item in raw)
        self.shift = (utcnow() - timedelta(minutes=6)) - newest
        self.entries: list[dict] = []
        for item in raw:
            snap = item["snapshot"]
            captured = parse_iso(snap["captured_at"]) + self.shift
            snap["captured_at"] = iso(captured)
            snap["expires_at"] = int(captured.timestamp()) + 7 * 86400
            snap["runtime"]["arch"] = "arm64"
            replays = []
            for replay in item["replays"]:
                copy = dict(replay)
                copy["at"] = iso(parse_iso(replay["at"]) + self.shift)
                replays.append(copy)
            group = dict(item["group"])
            group["first_seen"] = iso(parse_iso(group["first_seen"]) + self.shift)
            self.entries.append({
                "snapshot": snap,
                "index": dict(item["index"]),
                "group": group,
                "replays": replays,
                "captured": captured,
            })

    # ------------------------------------------------------------------ helpers

    @staticmethod
    def _in_scope(entry: dict, service: str, env: str) -> bool:
        snap = entry["snapshot"]
        return snap["service"] == service and snap["env"] == env

    @staticmethod
    def _sorted_replays(entry: dict) -> list[dict]:
        return sorted(entry["replays"], key=lambda r: r["at"])

    def _status(self, entry: dict) -> str:
        replays = self._sorted_replays(entry)
        if not replays:
            return "new"
        return "reproduced" if replays[-1]["outcome"] == "reproduced" else "not_reproducible"

    def services(self) -> dict:
        envs: dict[str, set[str]] = {}
        for entry in self.entries:
            snap = entry["snapshot"]
            envs.setdefault(snap["service"], set()).add(snap["env"])
        return {svc: sorted(vals) for svc, vals in envs.items()}

    @staticmethod
    def _crash_meta(entry: dict) -> dict:
        snap = entry["snapshot"]
        frames = snap["error"].get("frames") or []
        top = frames[-1] if frames else None
        req = snap["request"]
        return {
            "error_type": snap["error"]["type"],
            "message": snap["error"].get("message", ""),
            "route": req.get("route", ""),
            "method": req.get("method") or req.get("route", "").split(" ")[0],
            "top_frame": f"{top['file']}:{top['fn']}:{top['line']}" if top else "",
        }

    def _signature_rows(self, entries: list[dict]) -> list[dict]:
        rows = []
        for entry in sorted(entries, key=lambda e: e["captured"], reverse=True):
            snap = entry["snapshot"]
            replays = self._sorted_replays(entry)
            last = replays[-1] if replays else None
            rows.append({
                "signature": snap["signature"],
                **self._crash_meta(entry),
                "state": entry["group"]["state"],
                "count_total": entry["group"]["count_total"],
                "count_captured": entry["group"]["count_captured"],
                "first_seen": entry["group"]["first_seen"],
                "last_seen": snap["captured_at"],
                "latest_snapshot_id": snap["snapshot_id"],
                "replays": len(replays),
                "last_replay": ({"outcome": last["outcome"], "user": last["user"], "at": last["at"]} if last else None),
            })
        return rows

    def _recent_rows(self, entries: list[dict]) -> list[dict]:
        rows = []
        for entry in sorted(entries, key=lambda e: e["captured"], reverse=True):
            snap = entry["snapshot"]
            replays = self._sorted_replays(entry)
            last = replays[-1] if replays else None
            rows.append({
                "snapshot_id": snap["snapshot_id"],
                "captured_at": snap["captured_at"],
                **self._crash_meta(entry),
                "signature": snap["signature"],
                "signature_state": entry["group"]["state"],
                "status": self._status(entry),
                "replay_outcome": last["outcome"] if last else None,
            })
        return rows

    # -------------------------------------------------------------------- inbox

    def inbox(self, service: str, env: str) -> dict:
        with self.lock:
            entries = [e for e in self.entries if self._in_scope(e, service, env)]
            signatures = self._signature_rows(entries)
            recent = self._recent_rows(entries)
            now = utcnow()
            open_n = sum(1 for s in signatures if s["state"] in ("open", "regressed"))
            regressed_n = sum(1 for s in signatures if s["state"] == "regressed")
            resolved_n = sum(1 for s in signatures if s["state"] == "resolved")
            recent_24h = [s for s in signatures if now - parse_iso(s["last_seen"]) <= timedelta(hours=24)]
            crashes_24h = sum(s["count_total"] for s in recent_24h)
            kept_24h = sum(s["count_captured"] for s in recent_24h)

            all_replays = [r for e in entries for r in e["replays"]]
            reproduced = sum(1 for r in all_replays if r["outcome"] == "reproduced")
            durations = sorted(r["duration_ms"] for r in all_replays)
            median_ms = durations[len(durations) // 2] if durations else None

            faked = dropped = truncated = kept_values = 0
            ruleset = None
            for entry in entries:
                red = entry["snapshot"]["redaction"]
                counts = red.get("counts", {})
                faked += int(counts.get("faked", 0))
                dropped += int(counts.get("dropped", 0))
                truncated += int(counts.get("truncated", 0))
                kept_values += int(counts.get("kept", 0))
                ruleset = ruleset or red.get("ruleset_version")

            return {
                "service": service,
                "env": env,
                "services": self.services(),
                "stats": {
                    "open_signatures": open_n,
                    "regressed": regressed_n,
                    "resolved": resolved_n,
                    "total_signatures": len(signatures),
                    "crashes_24h": crashes_24h,
                    "snapshots_24h": kept_24h,
                    "signatures_24h": len(recent_24h),
                    "replay_total": len(all_replays),
                    "replay_reproduced": reproduced,
                    "reproduce_rate": round(100 * reproduced / len(all_replays)) if all_replays else None,
                    "median_replay_ms": median_ms,
                    "faked_values": faked,
                    "dropped_secrets": dropped,
                    "truncated_values": truncated,
                    "kept_values": kept_values,
                    "quarantined": 0,
                    "snapshots_rescanned": len(entries),
                },
                "ruleset_version": ruleset,
                "bugtime_lib": self.lib_version,
                "signatures": signatures,
                "recent": recent,
                "updated_at": iso(now),
            }

    # ------------------------------------------------------------------- detail

    def _timeline(self, entry: dict) -> list[dict]:
        snap = entry["snapshot"]
        idx = entry["index"]
        counts = snap["redaction"].get("counts", {})
        captured = entry["captured"]
        indexed_at = captured + timedelta(milliseconds=int(idx.get("indexed_after_ms", 800)) + 180)
        nodes = [
            {"key": "captured", "label": "Captured", "at": iso(captured), "tone": "ice",
             "detail": idx.get("function") or snap["runtime"].get("function", "")},
            {"key": "redacted", "label": "Redacted", "at": iso(captured + timedelta(milliseconds=4)), "tone": "ice",
             "detail": f"{counts.get('faked', 0)} faked, {counts.get('dropped', 0)} dropped"},
            {"key": "indexed", "label": "Indexed", "at": iso(indexed_at), "tone": "ice",
             "detail": "schema v1 valid, rescan clean"},
        ]
        if idx.get("alerted"):
            regressed = entry["group"]["state"] == "regressed"
            nodes.append({
                "key": "alerted", "label": "Alert sent", "at": iso(indexed_at + timedelta(milliseconds=340)),
                "tone": "amber" if regressed else "ice",
                "detail": "Regressed signature" if regressed else "New signature",
            })
        replays = self._sorted_replays(entry)
        if replays:
            for i, replay in enumerate(replays):
                suffix = "" if i == 0 else f" {i + 1}"
                nodes.append({
                    "key": "replayed", "label": f"Replayed{suffix}", "at": replay["at"],
                    "tone": OUTCOME_TONES.get(replay["outcome"], "muted"),
                    "detail": f"{OUTCOME_LABELS.get(replay['outcome'], replay['outcome'])} by {replay['user']}",
                })
        else:
            nodes.append({"key": "replayed", "label": "Replayed", "at": None, "tone": "pending",
                          "detail": "Awaiting first replay"})
        return nodes

    def detail(self, snapshot_id: str) -> dict | None:
        with self.lock:
            entry = next((e for e in self.entries if e["snapshot"]["snapshot_id"] == snapshot_id), None)
            if not entry:
                return None
            snap = entry["snapshot"]
            replays = self._sorted_replays(entry)
            return {
                "snapshot": snap,
                "index": {
                    "s3_bucket": entry["index"]["s3_bucket"],
                    "s3_key": entry["index"]["s3_key"],
                    "size_bytes": entry["index"]["size_bytes"],
                    "function": entry["index"]["function"],
                    "arch": entry["index"]["arch"],
                    "alerted": entry["index"]["alerted"],
                },
                "status": self._status(entry),
                "group": {
                    "state": entry["group"]["state"],
                    "count_total": entry["group"]["count_total"],
                    "count_captured": entry["group"]["count_captured"],
                    "first_seen": entry["group"]["first_seen"],
                    "last_seen": snap["captured_at"],
                },
                "replays": replays,
                "timeline": self._timeline(entry),
                "replay_command": f"bugtime replay {snap['snapshot_id']}",
                "updated_at": iso(utcnow()),
            }

    def record_replay(self, snapshot_id: str, user: str = "tirup") -> dict | None:
        """Demo replay: simulates a reproduced verdict so the UI flow is testable offline."""
        with self.lock:
            entry = next((e for e in self.entries if e["snapshot"]["snapshot_id"] == snapshot_id), None)
            if not entry:
                return None
            snap = entry["snapshot"]
            sig = snap["signature"]
            duration = 1400 + int(sig[:4], 16) % 620
            observed = sig
            observed_error = snap["error"]["type"]
            causes: list[str] = []
            if snap["error"]["type"] == "TimeoutError" and not any(r["outcome"] == "different_error" for r in entry["replays"]):
                observed = "9c41d0ae7b2f5e18"
                observed_error = "ConnectionError"
                causes = ["unrecorded_dependency"]
            entry["replays"].append({
                "at": iso(utcnow()),
                "user": user,
                "outcome": "reproduced" if observed == sig else "different_error",
                "duration_ms": duration,
                "likely_causes": causes,
                "cli_version": self.lib_version,
                "local_git_sha": str(snap["app"].get("version", "git:unknown")).split(":")[-1],
                "expected_signature": sig,
                "observed_signature": observed,
                "observed_error": observed_error,
                "simulated": True,
            })
            return self.detail(snapshot_id)

    # ----------------------------------------------------------------- replays

    def replays(self, service: str, env: str) -> dict:
        with self.lock:
            items = []
            entries = [e for e in self.entries if self._in_scope(e, service, env)]
            for entry in entries:
                snap = entry["snapshot"]
                for replay in self._sorted_replays(entry):
                    items.append({
                        "snapshot_id": snap["snapshot_id"],
                        **self._crash_meta(entry),
                        "signature_state": entry["group"]["state"],
                        "outcome": replay["outcome"],
                        "user": replay["user"],
                        "at": replay["at"],
                        "duration_ms": replay["duration_ms"],
                        "likely_causes": replay.get("likely_causes", []),
                        "expected_signature": replay["expected_signature"],
                        "observed_signature": replay["observed_signature"],
                        "observed_error": replay["observed_error"],
                        "simulated": bool(replay.get("simulated", False)),
                    })
            items.sort(key=lambda r: r["at"], reverse=True)
            reproduced = sum(1 for i in items if i["outcome"] == "reproduced")
            durations = sorted(i["duration_ms"] for i in items)
            return {
                "service": service, "env": env, "items": items,
                "stats": {
                    "total": len(items),
                    "reproduced": reproduced,
                    "reproduce_rate": round(100 * reproduced / len(items)) if items else None,
                    "median_duration_ms": durations[len(durations) // 2] if durations else None,
                },
                "updated_at": iso(utcnow()),
            }

    # ----------------------------------------------------------------- privacy

    def privacy(self, service: str, env: str) -> dict:
        with self.lock:
            entries = [e for e in self.entries if self._in_scope(e, service, env)]
            grouped: dict[tuple[str, str, str], dict] = {}
            totals = {"faked": 0, "dropped": 0, "truncated": 0, "kept": 0}
            rulesets: set[str] = set()
            for entry in entries:
                snap = entry["snapshot"]
                red = snap["redaction"]
                if red.get("ruleset_version"):
                    rulesets.add(red["ruleset_version"])
                counts = red.get("counts", {})
                for key in totals:
                    totals[key] += int(counts.get(key, 0))
                for fired in red.get("fired", []):
                    key = (fired["rule"], fired["action"], fired.get("kind") or "")
                    slot = grouped.setdefault(key, {"rule": fired["rule"], "action": fired["action"],
                                                    "kind": fired.get("kind") or "", "hits": 0, "paths": []})
                    slot["hits"] += int(fired.get("count", 1))
                    if fired["path"] not in slot["paths"]:
                        slot["paths"].append(fired["path"])
            rules = sorted(grouped.values(), key=lambda r: (-r["hits"], r["rule"]))
            return {
                "service": service, "env": env,
                "ruleset_versions": sorted(rulesets),
                "totals": {
                    **totals,
                    "quarantined": 0,
                    "snapshots_rescanned": len(entries),
                    "snapshots": len(entries),
                },
                "rules": rules,
                "updated_at": iso(utcnow()),
            }


# --------------------------------------------------------------------- HTTP app


STORE: DemoStore
DASHBOARD_DIR = DASH
API_SNAPSHOT_RE = re.compile(r"^/api/snapshots/([A-Za-z0-9]+)$")
API_REPLAY_RE = re.compile(r"^/api/snapshots/([A-Za-z0-9]+)/replay$")


class Handler(BaseHTTPRequestHandler):
    server_version = "BugtimeDashboard/0.1"
    protocol_version = "HTTP/1.1"

    # -- responses ----------------------------------------------------------

    def _send(self, status: int, body: bytes, content_type: str, *, cache: str = "no-store") -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", cache)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _json(self, status: int, payload: object) -> None:
        body = json.dumps(payload, ensure_ascii=False, default=str).encode("utf-8")
        self._send(status, body, "application/json; charset=utf-8")

    def _error(self, status: int, message: str) -> None:
        self._json(status, {"error": message})

    def _serve_file(self, path: Path) -> None:
        ctype = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        if path.suffix == ".js":
            ctype = "text/javascript; charset=utf-8"
        elif path.suffix in (".html", ".css", ".svg", ".json"):
            ctype = f"{ctype}; charset=utf-8" if "charset" not in ctype else ctype
        self._send(200, path.read_bytes(), ctype)

    # -- routing ------------------------------------------------------------

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        path = unquote(parsed.path)
        query = parse_qs(parsed.query)

        if path.startswith("/api/"):
            self._api_get(path, query)
            return

        self._static(path)

    def do_HEAD(self) -> None:  # noqa: N802
        self.do_GET()

    def do_POST(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        path = unquote(parsed.path)
        query = parse_qs(parsed.query)
        length = int(self.headers.get("Content-Length") or 0)
        if length:
            self.rfile.read(length)

        match = API_REPLAY_RE.match(path)
        if match:
            user = (query.get("user") or ["tirup"])[0][:40] or "tirup"
            detail = STORE.record_replay(match.group(1), user=user)
            if detail is None:
                self._error(404, "Snapshot not found")
            else:
                self._json(200, detail)
            return
        self._error(404, "Not found")

    def _api_get(self, path: str, query: dict) -> None:
        def q(name: str, default: str) -> str:
            return (query.get(name) or [default])[0]

        if path == "/api/inbox":
            payload = STORE.inbox(q("service", "orders-api"), q("env", "prod"))
            self._json(200, payload)
            return
        if path == "/api/replays":
            self._json(200, STORE.replays(q("service", "orders-api"), q("env", "prod")))
            return
        if path == "/api/privacy":
            self._json(200, STORE.privacy(q("service", "orders-api"), q("env", "prod")))
            return
        match = API_SNAPSHOT_RE.match(path)
        if match:
            detail = STORE.detail(match.group(1))
            if detail is None:
                self._error(404, "Snapshot not found")
            else:
                self._json(200, detail)
            return
        self._error(404, "Unknown API route")

    def _static(self, path: str) -> None:
        root = DASHBOARD_DIR.resolve()
        rel = path.lstrip("/") or "index.html"
        if rel.startswith("mock/") or rel.startswith("server.py") or rel.endswith(".py"):
            self._send(404, b"Not found", "text/plain; charset=utf-8")
            return
        candidate = (root / rel).resolve()
        try:
            candidate.relative_to(root)
        except ValueError:
            self._send(403, b"Forbidden", "text/plain; charset=utf-8")
            return
        if candidate.is_file():
            self._serve_file(candidate)
            return
        if "." not in Path(rel).name:
            # Client side route: let the single page app render it (including its 404 view).
            self._serve_file(root / "index.html")
            return
        self._send(404, b"Not found", "text/plain; charset=utf-8")

    def log_message(self, fmt: str, *args) -> None:  # quiet request logs
        pass


def main() -> None:
    parser = argparse.ArgumentParser(description="Bug Time Machine dashboard dev server")
    parser.add_argument("--port", type=int, default=5173)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--data", type=Path, default=DATA_PATH)
    args = parser.parse_args()

    global STORE, DASHBOARD_DIR
    DASHBOARD_DIR = DASH
    STORE = DemoStore(json.loads(args.data.read_text(encoding="utf-8")))

    mimetypes.add_type("font/woff2", ".woff2")
    mimetypes.add_type("image/svg+xml", ".svg")
    mimetypes.add_type("text/javascript", ".js")

    class Server(ThreadingHTTPServer):
        allow_reuse_address = True
        daemon_threads = True

        def handle_error(self, request, client_address):
            import sys
            exc = sys.exc_info()[1]
            if isinstance(exc, (ConnectionResetError, ConnectionAbortedError, BrokenPipeError)):
                return  # browser closed the keep-alive socket; not an error
            super().handle_error(request, client_address)

    httpd = Server((args.host, args.port), Handler)
    print(f"Bug Time Machine dashboard -> http://localhost:{args.port}", flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()


if __name__ == "__main__":
    main()
