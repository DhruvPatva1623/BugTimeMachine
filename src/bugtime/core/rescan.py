"""Second-pass personal-data scan, run by the indexer on every stored snapshot.

Safety net behind the "0 personal data in stored snapshots" metric. The redactor
already faked or dropped every path listed in the manifest; this pass looks at the
strings the redactor left untouched and flags any that still match a PII pattern.
A hit means a redaction bug (or a snapshot not written by bugtime) -> quarantine.
"""

from __future__ import annotations

from bugtime.core.detect import find_pii
from bugtime.core.redact import VERBATIM_PATHS, iter_event_strings


def rescan(snapshot: dict) -> list[dict]:
    """Findings as [{path, kinds}] - never the values themselves."""
    manifest = snapshot.get("redaction") or {}
    touched = {f.get("path") for f in manifest.get("fired", [])}
    findings: list[dict] = []

    def check(path: str, value: str) -> None:
        if path in touched or path in VERBATIM_PATHS:
            return
        hits = find_pii(value)
        if hits:
            findings.append({"path": path, "kinds": sorted({h[2] for h in hits})})

    event = (snapshot.get("request") or {}).get("event") or {}
    for path, value in iter_event_strings(event):
        check(path, value)

    message = (snapshot.get("error") or {}).get("message")
    if isinstance(message, str):
        check("error.message", message)

    for name, value in ((snapshot.get("environment") or {}).get("values") or {}).items():
        if isinstance(value, str):
            check(f"environment.{name}", value)

    return findings
