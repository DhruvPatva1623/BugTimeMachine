"""Error signatures: group crashes that are 'the same bug'.

signature = sha256(error type | route template | top in-app frames as file:function)[:16]
Line numbers are left out so a signature survives unrelated edits to the file.
"""

from __future__ import annotations

import hashlib
import os
import re
import sysconfig
import traceback
from types import TracebackType

_BUGTIME_DIR = os.path.normcase(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_STDLIB_DIR = os.path.normcase(os.path.abspath(sysconfig.get_paths()["stdlib"]))
_LIB_MARKERS = ("site-packages", "dist-packages", "/var/runtime/", "/var/lang/lib/", "/var/task/bugtime/")

MAX_FRAMES = 5


def _is_bugtime(filename: str) -> bool:
    return os.path.normcase(os.path.abspath(filename)).startswith(_BUGTIME_DIR + os.sep)


def _is_library(filename: str) -> bool:
    if filename.startswith("<"):
        return True
    if _is_bugtime(filename):
        return True
    norm = os.path.normcase(os.path.abspath(filename))
    if norm.startswith(_STDLIB_DIR + os.sep) and "site-packages" not in norm:
        return True
    return "site-packages" in norm or "dist-packages" in norm or "/var/runtime/" in filename


def relative_path(filename: str) -> str:
    f = filename.replace("\\", "/")
    roots = [os.environ.get("LAMBDA_TASK_ROOT", "/var/task"), "/var/task", os.getcwd()]
    for root in roots:
        prefix = root.replace("\\", "/").rstrip("/") + "/"
        if os.name == "nt":
            if f.lower().startswith(prefix.lower()):
                return f[len(prefix):]
        elif f.startswith(prefix):
            return f[len(prefix):]
    return f


def frames_from_traceback(tb: TracebackType | None, limit: int = MAX_FRAMES) -> list[dict]:
    if tb is None:
        return []
    stack = traceback.extract_tb(tb)
    app = [f for f in stack if not _is_library(f.filename)]
    chosen = (app or [f for f in stack if not _is_bugtime(f.filename)])[-limit:]
    return [{"file": relative_path(f.filename), "fn": f.name, "line": f.lineno} for f in chosen]


_FRAME_RE = re.compile(r'File "([^"]+)", line (\d+), in ([^\s\n]+)')


def frames_from_trace_text(lines: list[str] | str, limit: int = MAX_FRAMES) -> list[dict]:
    """Parse a Lambda `stackTrace` (or any Python traceback text) into frames."""
    text = "".join(lines) if isinstance(lines, list) else lines
    frames = []
    for file, line, fn in _FRAME_RE.findall(text):
        unix = file.replace("\\", "/")
        if unix.startswith("<") or any(m in unix for m in _LIB_MARKERS) or _is_bugtime(file):
            continue
        frames.append({"file": relative_path(file), "fn": fn, "line": int(line)})
    return frames[-limit:]


def compute_signature(error_type: str | None, route: str | None, frames: list[dict]) -> str:
    parts = [error_type or "", route or ""] + [f"{f['file']}:{f['fn']}" for f in frames]
    return hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()[:16]
