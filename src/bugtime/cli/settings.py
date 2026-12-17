"""CLI settings: where the table/bucket live and which AWS profile to use.

Resolution order (later wins):
  ~/.bugtime/cli.json  ->  <project>/.bugtime/cli.json  ->  bugtime.toml (service/env)  ->  env vars
`bugtime init` writes <project>/.bugtime/cli.json from the deployed CloudFormation stack outputs.
"""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass
from pathlib import Path

from bugtime.core.config import load_config


@dataclass
class CliSettings:
    table: str | None = None
    bucket: str | None = None
    region: str | None = None
    profile: str | None = None
    service: str | None = None
    env: str | None = None
    stack: str | None = None


def _read(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def project_settings_path(project_dir: Path) -> Path:
    return project_dir / ".bugtime" / "cli.json"


def load_settings(project_dir: Path) -> CliSettings:
    merged: dict = {}
    for p in (Path.home() / ".bugtime" / "cli.json", project_settings_path(project_dir)):
        merged.update({k: v for k, v in _read(p).items() if v})
    toml = project_dir / "bugtime.toml"
    if toml.is_file():
        cfg = load_config(toml, environ={})
        merged.setdefault("service", cfg.service)
        merged.setdefault("env", cfg.env)
    env_map = {"BUGTIME_TABLE": "table", "BUGTIME_BUCKET": "bucket", "AWS_REGION": "region",
               "AWS_PROFILE": "profile", "BUGTIME_SERVICE": "service", "BUGTIME_ENV": "env"}
    for var, attr in env_map.items():
        if os.environ.get(var):
            merged[attr] = os.environ[var]
    known = set(CliSettings.__dataclass_fields__)
    return CliSettings(**{k: v for k, v in merged.items() if k in known})


def save_settings(project_dir: Path, settings: CliSettings) -> Path:
    path = project_settings_path(project_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({k: v for k, v in asdict(settings).items() if v}, indent=2), encoding="utf-8")
    return path
