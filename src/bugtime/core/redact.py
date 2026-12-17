"""Redaction engine. Runs inside the application process, before anything leaves it.

Policy (PRD "Privacy and security requirements"):
1. Secrets (auth headers, cookies, tokens, passwords) are dropped entirely.
2. Built-in structural fields of the Lambda event are kept verbatim (method, route, ids).
3. Config `safe_fields` are kept, but personal-data patterns inside them are still faked.
4. Field-name rules (email, phone, name, ...) -> typed, shape-preserving fake.
5. Everything else (allow-list first): strings faked, long numbers faked,
   booleans/null/short numbers kept, array lengths and key order kept.

The manifest records which rule fired on which path. It never contains original values.
"""

from __future__ import annotations

import base64
import json
import math
import re
from collections import Counter
from typing import Any, Iterator
from urllib.parse import parse_qsl, urlencode

from bugtime.core.detect import find_pii, full_match_kind, is_secret_key, kind_for_key, norm_key
from bugtime.core.fakes import fake_number, fake_string, rng_for

RULESET_VERSION = "2026.12.1"

_TOP_LABEL = {
    "headers": "headers",
    "multiValueHeaders": "headers",
    "queryStringParameters": "query",
    "multiValueQueryStringParameters": "query",
}
_HEADER_KEYS = frozenset({"headers", "multiValueHeaders"})

# Kept exactly as-is and never scanned: infrastructure identifiers, not personal data.
VERBATIM_PATHS = frozenset({
    "version", "routeKey", "httpMethod", "resource", "isBase64Encoded",
    "requestContext.accountId", "requestContext.apiId", "requestContext.domainName",
    "requestContext.domainPrefix", "requestContext.stage", "requestContext.requestId",
    "requestContext.extendedRequestId", "requestContext.routeKey", "requestContext.time",
    "requestContext.timeEpoch", "requestContext.requestTime", "requestContext.requestTimeEpoch",
    "requestContext.resourceId", "requestContext.resourcePath", "requestContext.httpMethod",
    "requestContext.protocol", "requestContext.http.method", "requestContext.http.protocol",
    "requestContext.elb.targetGroupArn",
    "headers.content-type", "headers.content-length", "headers.accept", "headers.accept-encoding",
    "headers.accept-language", "headers.host", "headers.x-forwarded-proto", "headers.x-forwarded-port",
    "headers.x-amzn-trace-id", "headers.cache-control", "headers.connection", "headers.content-encoding",
})
# URL paths: path-parameter values are swapped for their fakes, then patterns are scrubbed.
_PATH_LIKE = frozenset({"rawPath", "path", "requestContext.path", "requestContext.http.path"})


_SHORT_NUMBER = re.compile(r"^-?\d{1,6}(\.\d+)?$")


_SHORT_NUMBER = re.compile(r"^-?\d{1,6}(\.\d+)?$")


def _pkey(path: tuple[str, ...]) -> str:
    return ".".join(path)


def _parse_pattern(pattern: str) -> list[str]:
    return [s.lower() for s in pattern.replace("[]", ".").split(".") if s]


def content_type_of(event: dict) -> str:
    for section in ("headers", "multiValueHeaders"):
        headers = event.get(section) or {}
        if isinstance(headers, dict):
            for k, v in headers.items():
                if str(k).lower() == "content-type":
                    if isinstance(v, list):
                        v = v[0] if v else ""
                    return str(v).lower()
    return ""


def decode_body(body: str, is_b64: bool) -> str | None:
    """Body as text, or None if it is binary / undecodable."""
    if not is_b64:
        return body
    try:
        raw = base64.b64decode(body)
        return raw.decode("utf-8")
    except (ValueError, UnicodeDecodeError):
        return None


def body_kind(text: str, ctype: str) -> str:
    if "x-www-form-urlencoded" in ctype:
        return "form"
    if "json" in ctype or (not ctype and text.lstrip()[:1] in ("{", "[")):
        try:
            json.loads(text)
            return "json"
        except ValueError:
            return "text"
    return "text"


class Redactor:
    """One instance per snapshot (it accumulates the manifest)."""

    def __init__(self, salt: bytes, safe_fields: tuple[str, ...] | list[str] = ()):
        self.salt = salt
        self._safe = [_parse_pattern(p) for p in safe_fields if p]
        self._fired: Counter[tuple[str, str, str, str | None]] = Counter()
        self._counts: Counter[str] = Counter()
        self._replacements: dict[str, str] = {}
        self._path_map: dict[str, str] = {}
        self.truncated = False

    # ---------------------------------------------------------------- public API

    def redact_event(self, event: Any) -> Any:
        if not isinstance(event, dict):
            return self._walk(event, ("event",), None, None, False)

        path_params = event.get("pathParameters")
        redacted_pp = path_params
        if isinstance(path_params, dict):
            redacted_pp = {}
            for k, v in path_params.items():
                ks = str(k)
                nv = self._walk(v, ("pathParameters", ks), ks, kind_for_key(ks), False)
                redacted_pp[k] = nv
                if isinstance(v, str) and isinstance(nv, str) and v != nv:
                    self._path_map[v] = nv

        out: dict[str, Any] = {}
        for k, v in event.items():
            if k == "pathParameters":
                out[k] = redacted_pp
            elif k == "cookies":
                self._fire(("cookies",), "secret.cookie", "dropped", None)
            elif k == "body":
                out[k] = self._body(event)
            elif k == "rawQueryString":
                out[k] = self._query_string(v, ("query",))
            else:
                out[k] = self._walk(v, (_TOP_LABEL.get(k, k),), k, None, k in _HEADER_KEYS)
        return out

    def scrub_message(self, message: str) -> str:
        """Exception messages: replace values seen in the request, then scrub patterns."""
        out = message
        for original in sorted(self._replacements, key=len, reverse=True):
            out = out.replace(original, self._replacements[original])
        out = self._scrub(out)
        if out != message:
            self._fire(("error", "message"), "message", "faked", None)
        return out

    def redact_env(self, environ: dict[str, str], allowlist: tuple[str, ...] | list[str]) -> dict:
        allow = set(allowlist)
        values: dict[str, str] = {}
        names: list[str] = []
        for name in sorted(environ):
            if name in allow and not is_secret_key(name):
                raw = str(environ[name])
                new = self._scrub(raw)
                if new != raw:
                    self._fire(("environment", name), "pattern", "faked", None)
                values[name] = new
            else:
                names.append(name)
        return {"values": values, "names_only": names}

    def manifest(self) -> dict:
        return {
            "ruleset_version": RULESET_VERSION,
            "fired": [
                {"path": p, "rule": r, "action": a, "kind": k, "count": c}
                for (p, r, a, k), c in sorted(self._fired.items(), key=lambda kv: kv[0][0])
            ],
            "counts": dict(self._counts),
            "truncated": self.truncated,
        }

    def fake(self, kind: str, value: str) -> str:
        out = fake_string(kind, value, rng_for(self.salt, value))
        if len(value) >= 4:
            self._replacements[value] = out
        return out

    # ---------------------------------------------------------------- internals

    def _fire(self, path: tuple[str, ...], rule: str, action: str, kind: str | None) -> None:
        self._fired[(_pkey(path), rule, action, kind)] += 1
        self._counts[action] += 1

    def _kept(self) -> None:
        self._counts["kept"] += 1

    def _is_safe(self, path: tuple[str, ...]) -> bool:
        segs = [s.lower() for s in path if s != "[]"]
        for pat in self._safe:
            n = len(pat)
            if n <= len(segs) and all(a == "*" or a == b for a, b in zip(pat, segs[-n:])):
                return True
        return False

    def _walk(self, value: Any, path: tuple[str, ...], key: str | None, kind: str | None,
              lower_keys: bool) -> Any:
        if isinstance(value, dict):
            out = {}
            for k, v in value.items():
                ks = str(k)
                p = path + ((ks.lower() if lower_keys else ks),)
                if is_secret_key(ks):
                    self._fire(p, "secret.name", "dropped", None)
                    continue
                out[k] = self._walk(v, p, ks, kind_for_key(ks) or kind, False)
            return out
        if isinstance(value, list):
            return [self._walk(v, path + ("[]",), key, kind, False) for v in value]
        if value is None or isinstance(value, bool):
            self._kept()
            return value
        if isinstance(value, (int, float)):
            return self._number(value, path, kind)
        return self._string(value if isinstance(value, str) else str(value), path, key, kind)

    def _number(self, n: int | float, path: tuple[str, ...], kind: str | None) -> int | float:
        if _pkey(path) in VERBATIM_PATHS or self._is_safe(path):
            self._kept()
            return n
        if isinstance(n, float) and not math.isfinite(n):
            self._kept()
            return n
        digits = len(str(abs(int(n))))
        if kind or digits >= 7:
            self._fire(path, f"name.{kind}" if kind else "number.long", "faked", "number")
            return fake_number(n, rng_for(self.salt, repr(n)))
        self._kept()
        return n

    def _string(self, s: str, path: tuple[str, ...], key: str | None, kind: str | None) -> str:
        if s == "":
            return s
        p = _pkey(path)
        if p in VERBATIM_PATHS:
            self._kept()
            return s
        if key is not None and norm_key(key) == "useragent":
            product = s.split(" ", 1)[0]
            if product != s:
                self._fire(path, "header.user_agent", "truncated", None)
            return product
        if p in _PATH_LIKE:
            return self._url_path(s, path)
        if self._is_safe(path):
            out = self._scrub(s)
            if out != s:
                self._fire(path, "pattern", "faked", None)
            else:
                self._kept()
            return out
        if kind == "ip":
            out = self._scrub(s)
            if out == s:
                out = self.fake("string", s)
            self._fire(path, "name.ip", "faked", "ip")
            return out
        if kind:
            self._fire(path, f"name.{kind}", "faked", kind)
            return self.fake(kind, s)
        if _SHORT_NUMBER.match(s):
            # Same rule as JSON numbers: short numerics ("0", "42", "3.5") are kept, so
            # bugs like `100 / int(qty)` with qty="0" still reproduce.
            self._kept()
            return s
        hit = full_match_kind(s)
        if hit:
            self._fire(path, f"pattern.{hit}", "faked", hit)
            return self.fake(hit, s)
        self._fire(path, "default.string", "faked", "string")
        # Free text: detected values get their typed (consistent) fake, the rest is shape-faked.
        return self._scrub(s, filler=True)

    def _scrub(self, text: str, filler: bool = False) -> str:
        """Fake detected personal data in `text`. With filler=True also shape-fake the gaps."""
        hits = find_pii(text)
        if not hits:
            return self.fake("string", text) if filler else text
        parts: list[str] = []
        pos = 0
        for s, e, kind in hits:
            gap = text[pos:s]
            parts.append(self.fake("string", gap) if filler and gap else gap)
            parts.append(self.fake(kind, text[s:e]))
            pos = e
        tail = text[pos:]
        parts.append(self.fake("string", tail) if filler and tail else tail)
        return "".join(parts)

    def _url_path(self, s: str, path: tuple[str, ...]) -> str:
        out = "/".join(self._path_map[seg] if seg in self._path_map else self._scrub(seg)
                       for seg in s.split("/"))
        if out != s:
            self._fire(path, "path", "faked", None)
        else:
            self._kept()
        return out

    def _query_string(self, qs: Any, base: tuple[str, ...]) -> Any:
        if not isinstance(qs, str) or qs == "":
            return qs
        pairs = []
        for k, v in parse_qsl(qs, keep_blank_values=True):
            if is_secret_key(k):
                self._fire(base + (k,), "secret.name", "dropped", None)
                continue
            pairs.append((k, self._walk(v, base + (k,), k, kind_for_key(k), False)))
        return urlencode(pairs)

    def _body(self, event: dict) -> Any:
        body = event.get("body")
        if body is None or body == "":
            return body
        if not isinstance(body, str):
            return self._walk(body, ("body",), None, None, False)
        is_b64 = bool(event.get("isBase64Encoded"))
        ctype = content_type_of(event)
        if "multipart/" in ctype:
            self._fire(("body",), "body.multipart", "dropped", None)
            return ""
        text = decode_body(body, is_b64)
        if text is None:
            self._fire(("body",), "body.binary", "dropped", None)
            return ""
        kind = body_kind(text, ctype)
        if kind == "json":
            out = json.dumps(self._walk(json.loads(text), ("body",), None, None, False), ensure_ascii=False)
        elif kind == "form":
            out = self._query_string(text, ("body",))
        else:
            out = self._walk(text, ("body",), None, None, False)
        return base64.b64encode(out.encode("utf-8")).decode("ascii") if is_b64 else out


# ------------------------------------------------------------------ for re-scan

def _iter(value: Any, path: tuple[str, ...], lower: bool) -> Iterator[tuple[str, str]]:
    if isinstance(value, dict):
        for k, v in value.items():
            yield from _iter(v, path + ((str(k).lower() if lower else str(k)),), False)
    elif isinstance(value, list):
        for v in value:
            yield from _iter(v, path + ("[]",), False)
    elif isinstance(value, str):
        yield _pkey(path), value


def iter_event_strings(event: Any) -> Iterator[tuple[str, str]]:
    """Yield (path, string) for every string in an event, using the Redactor's path scheme."""
    if not isinstance(event, dict):
        yield from _iter(event, ("event",), False)
        return
    for k, v in event.items():
        if k == "body":
            body = v
            if not isinstance(body, str) or body == "":
                yield from _iter(body, ("body",), False)
                continue
            text = decode_body(body, bool(event.get("isBase64Encoded")))
            if text is None:
                continue
            ctype = content_type_of(event)
            kind = body_kind(text, ctype)
            if kind == "json":
                yield from _iter(json.loads(text), ("body",), False)
            elif kind == "form":
                for qk, qv in parse_qsl(text, keep_blank_values=True):
                    yield _pkey(("body", qk)), qv
            else:
                yield "body", text
        elif k == "rawQueryString" and isinstance(v, str):
            for qk, qv in parse_qsl(v, keep_blank_values=True):
                yield _pkey(("query", qk)), qv
        else:
            yield from _iter(v, (_TOP_LABEL.get(k, k),), k in _HEADER_KEYS)
