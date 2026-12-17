"""Replay a snapshot locally with SAM CLI (container runtime: Finch or Docker).

Steps: write workspace files -> (optional) git worktree at the captured version ->
`sam build` -> `sam local invoke <Function> --event event.json --env-vars env.json` ->
read the BUGTIME_REPLAY_RESULT marker (or the Lambda error JSON) -> compare signatures.
"""

from __future__ import annotations

import json
import platform
import re
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from bugtime.capture.core import REPLAY_MARKER
from bugtime.core.signature import compute_signature, frames_from_trace_text

TEMPLATE_NAMES = ("template.yaml", "template.yml", "template.json")


@dataclass
class ReplayPlan:
    snapshot_id: str
    workdir: Path
    project_dir: Path
    event_path: Path
    env_path: Path
    function_id: str
    template: Path | None
    commands: list[list[str]] = field(default_factory=list)
    missing_env: list[str] = field(default_factory=list)
    missing_env: list[str] = field(default_factory=list)


# ------------------------------------------------------------------- workspace

def write_workspace(snapshot: dict, project_dir: Path) -> tuple[Path, Path, Path, list[str]]:
    """Writes .bugtime/<id>/{snapshot,event,env}.json. Returns paths and env names with no value."""
    sid = snapshot["snapshot_id"]
    workdir = project_dir / ".bugtime" / sid
    workdir.mkdir(parents=True, exist_ok=True)
    (workdir / "snapshot.json").write_text(json.dumps(snapshot, indent=2), encoding="utf-8")

    event_path = workdir / "event.json"
    event_path.write_text(json.dumps(snapshot["request"]["event"], indent=2), encoding="utf-8")

    env_values = dict((snapshot.get("environment") or {}).get("values") or {})
    local_overrides = project_dir / ".bugtime" / "env.local.json"
    if local_overrides.is_file():
        env_values.update(json.loads(local_overrides.read_text(encoding="utf-8")))
    env_values["BUGTIME_MODE"] = "replay"
    env_values["BUGTIME_ENABLED"] = "true"
    env_path = workdir / "env.json"
    # SAM: "Parameters" applies to every function. Only variables declared in the
    # template's Environment section are passed through.
    env_path.write_text(json.dumps({"Parameters": {k: str(v) for k, v in env_values.items()}}, indent=2),
                        encoding="utf-8")

    names_only = (snapshot.get("environment") or {}).get("names_only") or []
    missing = [n for n in names_only
               if not n.startswith(("AWS_", "_", "LAMBDA_")) and n not in env_values]
    return workdir, event_path, env_path, missing


# ----------------------------------------------------------- function mapping

def find_template(project_dir: Path) -> Path | None:
    for name in TEMPLATE_NAMES:
        if (project_dir / name).is_file():
            return project_dir / name
    return None


def template_functions(template: Path) -> list[str]:
    """Logical IDs of AWS::Serverless::Function / AWS::Lambda::Function (no YAML lib needed)."""
    text = template.read_text(encoding="utf-8")
    ids = []
    current = None
    for line in text.splitlines():
        m = re.match(r"^  ([A-Za-z0-9]+):\s*$", line)
        if m:
            current = m.group(1)
            continue
        if current and re.match(r"^\s+Type:\s*['\"]?AWS::(Serverless::Function|Lambda::Function)", line):
            ids.append(current)
            current = None
    return ids


def resolve_function(snapshot: dict, functions_map: dict[str, str], template: Path | None,
                     explicit: str | None) -> str:
    if explicit:
        return explicit
    deployed = (snapshot.get("runtime") or {}).get("function") or ""
    if deployed in functions_map:
        return functions_map[deployed]
    if template:
        candidates = template_functions(template)
        matches = [c for c in candidates if c in deployed]
        if len(matches) == 1:
            return matches[0]
        if len(candidates) == 1:
            return candidates[0]
    raise ValueError(
        f"Cannot map deployed function '{deployed}' to a SAM logical ID. "
        "Pass --function <LogicalId> or add it under [bugtime.functions] in bugtime.toml."
    )


# -------------------------------------------------------------------- git

def git_sha(project_dir: Path) -> str | None:
    git = shutil.which("git")
    if not git:
        return None
    r = subprocess.run([git, "rev-parse", "--short=7", "HEAD"], cwd=project_dir,
                       capture_output=True, text=True)
    return r.stdout.strip() or None if r.returncode == 0 else None


def captured_sha(snapshot: dict) -> str | None:
    version = (snapshot.get("app") or {}).get("version") or ""
    m = re.search(r"([0-9a-f]{7,40})$", version.removeprefix("git:"))
    return m.group(1) if m else None


def checkout_worktree(project_dir: Path, sha: str) -> Path:
    target = project_dir / ".bugtime" / "worktrees" / sha
    if not target.exists():
        subprocess.run([shutil.which("git") or "git", "worktree", "add", "--detach", str(target), sha],
                       cwd=project_dir, check=True)
    return target


# -------------------------------------------------------------------- run

def build_plan(snapshot: dict, project_dir: Path, function_id: str, template: Path | None,
               build: bool = True) -> ReplayPlan:
    workdir, event_path, env_path, missing = write_workspace(snapshot, project_dir)
    sam = shutil.which("sam") or "sam"
    commands = []
    if build:
        cmd = [sam, "build"]
        if template:
            cmd += ["--template-file", str(template)]
        commands.append(cmd)
    invoke = [sam, "local", "invoke", function_id, "--event", str(event_path), "--env-vars", str(env_path)]
    if template and not build:
        invoke += ["--template-file", str(template)]
    commands.append(invoke)
    return ReplayPlan(snapshot["snapshot_id"], workdir, project_dir, event_path, env_path,
                      function_id, template, commands, missing)


def run_plan(plan: ReplayPlan) -> tuple[int, str]:
    output = []
    code = 0
    for cmd in plan.commands:
        r = subprocess.run(cmd, cwd=plan.project_dir, capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
        output.append(r.stdout)
        output.append(r.stderr)
        code = r.returncode
        if cmd[1] == "build" and r.returncode != 0:
            break
    log = "\n".join(output)
    (plan.workdir / "replay.log").write_text(log, encoding="utf-8")
    return code, log


# ---------------------------------------------------------------- verdict

def parse_observed(output: str, route: str | None) -> dict | None:
    """What happened locally: from the capture marker, else from the Lambda error JSON."""
    for line in output.splitlines():
        idx = line.find(REPLAY_MARKER)
        if idx >= 0:
            try:
                return json.loads(line[idx + len(REPLAY_MARKER):].strip())
            except ValueError:
                continue
    for line in reversed(output.splitlines()):
        line = line.strip()
        if line.startswith("{") and '"errorType"' in line:
            try:
                err = json.loads(line)
            except ValueError:
                continue
            frames = frames_from_trace_text(err.get("stackTrace") or [])
            return {
                "error_type": err.get("errorType"),
                "signature": compute_signature(err.get("errorType"), route, frames),
                "frames": frames,
            }
    return None


def verdict(snapshot: dict, observed: dict | None, *, local_sha: str | None,
            missing_env: list[str], build_failed: bool = False) -> dict:
    expected = snapshot["signature"]
    causes = []
    cap_sha = captured_sha(snapshot)
    if cap_sha and local_sha and not cap_sha.startswith(local_sha) and not local_sha.startswith(cap_sha):
        causes.append("version_mismatch")
    if missing_env:
        causes.append("missing_env")
    if (snapshot.get("request") or {}).get("truncated"):
        causes.append("request_truncated")
    machine = platform.machine().lower()
    local_arch = "arm64" if machine in ("arm64", "aarch64") else "x86_64"
    if (snapshot.get("runtime") or {}).get("arch") not in (None, local_arch):
        causes.append("arch_mismatch_emulated")

    if build_failed:
        outcome = "setup_failed"
    elif observed is None:
        outcome = "no_error"
        causes.append("unrecorded_dependency_or_external_state")
    elif observed.get("signature") == expected:
        outcome = "reproduced"
    else:
        outcome = "different_error"

    return {
        "outcome": outcome,
        "expected_signature": expected,
        "observed_signature": (observed or {}).get("signature"),
        "observed_error": (observed or {}).get("error_type"),
        "likely_causes": causes if outcome != "reproduced" else [],
        "local_git_sha": local_sha,
    }
