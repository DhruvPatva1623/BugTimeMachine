"""`bugtime` command line.

    bugtime init --stack BugtimeStack          # read table/bucket from your deployed stack
    bugtime doctor                             # check AWS login, SAM, Finch/Docker
    bugtime list [--by-signature] [--json]     # recent crashes
    bugtime show <id>                          # metadata, redaction manifest, replay history
    bugtime replay <id>                        # reproduce locally
    bugtime test add <id> --handler app:handler
    bugtime rules test payload.json            # see what redaction does to a sample
"""

from __future__ import annotations

import json
import shutil
import sys
import time
from pathlib import Path

import click

from bugtime.cli import replay as rp
from bugtime.cli.settings import CliSettings, load_settings, save_settings
from bugtime.core.config import load_config
from bugtime.core.redact import Redactor
from bugtime.core.rescan import rescan


def _session(settings: CliSettings):
    import boto3

    return boto3.Session(profile_name=settings.profile or None, region_name=settings.region or None)


def _store(settings: CliSettings):
    from bugtime.cli.store import Store

    if not settings.table:
        raise click.ClickException("No table configured. Run `bugtime init --stack BugtimeStack` first.")
    return Store(settings.table, settings.bucket, session=_session(settings))


def _table(rows: list[list[str]], headers: list[str]) -> None:
    widths = [max(len(str(x)) for x in col) for col in zip(headers, *rows)] if rows else [len(h) for h in headers]
    fmt = "  ".join(f"{{:<{w}}}" for w in widths)
    click.echo(fmt.format(*headers))
    click.echo(fmt.format(*["-" * w for w in widths]))
    for r in rows:
        click.echo(fmt.format(*[str(x) for x in r]))


@click.group()
@click.option("--project-dir", type=click.Path(file_okay=False, path_type=Path), default=Path("."),
              show_default=True, help="Folder containing bugtime.toml / template.yaml.")
@click.option("--profile", default=None, help="AWS profile (overrides settings).")
@click.option("--region", default=None, help="AWS region (overrides settings).")
@click.pass_context
def cli(ctx: click.Context, project_dir: Path, profile: str | None, region: str | None) -> None:
    """Bug Time Machine: reproduce production crashes locally, without personal data."""
    project_dir = project_dir.resolve()
    settings = load_settings(project_dir)
    if profile:
        settings.profile = profile
    if region:
        settings.region = region
    ctx.obj = {"project_dir": project_dir, "settings": settings}


# ------------------------------------------------------------------- init

@cli.command()
@click.option("--stack", default="BugtimeStack", show_default=True)
@click.option("--service", default=None)
@click.option("--env", "env_name", default=None)
@click.pass_context
def init(ctx: click.Context, stack: str, service: str | None, env_name: str | None) -> None:
    """Read table/bucket names from the deployed CloudFormation stack."""
    settings: CliSettings = ctx.obj["settings"]
    cfn = _session(settings).client("cloudformation")
    try:
        outputs = cfn.describe_stacks(StackName=stack)["Stacks"][0].get("Outputs", [])
    except Exception as e:  # noqa: BLE001
        raise click.ClickException(f"Could not read stack '{stack}': {e}") from e
    out = {o["OutputKey"]: o["OutputValue"] for o in outputs}
    settings.table = out.get("TableName")
    settings.bucket = out.get("BucketName")
    settings.region = out.get("Region") or settings.region
    settings.stack = stack
    if service:
        settings.service = service
    if env_name:
        settings.env = env_name
    path = save_settings(ctx.obj["project_dir"], settings)
    click.echo(f"Saved {path}")
    click.echo(f"  table={settings.table}\n  bucket={settings.bucket}\n  region={settings.region}")


# ----------------------------------------------------------------- doctor

@cli.command()
@click.pass_context
def doctor(ctx: click.Context) -> None:
    """Check AWS login, SAM CLI, container runtime and settings."""
    settings: CliSettings = ctx.obj["settings"]
    ok = True

    def line(passed: bool, label: str, detail: str = "") -> None:
        nonlocal ok
        ok = ok and passed
        click.echo(f"[{'ok' if passed else '!!'}] {label}" + (f" - {detail}" if detail else ""))

    try:
        ident = _session(settings).client("sts").get_caller_identity()
        line(True, "AWS credentials", ident["Arn"])
    except Exception as e:  # noqa: BLE001
        line(False, "AWS credentials", f"{type(e).__name__}. Run: aws sso login --profile <name>")
    line(bool(shutil.which("sam")), "SAM CLI", shutil.which("sam") or "install: winget install Amazon.SAM-CLI")
    runtime = shutil.which("finch") or shutil.which("docker")
    line(bool(runtime), "Container runtime (Finch or Docker)", runtime or "install Finch or Docker Desktop")
    line(bool(settings.table), "Settings", f"table={settings.table} service={settings.service} env={settings.env}")
    project = ctx.obj["project_dir"]
    line(bool(rp.find_template(project)), "SAM template", str(rp.find_template(project) or "none in project dir"))
    sys.exit(0 if ok else 1)


# ------------------------------------------------------------------- list

@cli.command("list")
@click.option("--service", default=None)
@click.option("--env", "env_name", default=None)
@click.option("--limit", default=20, show_default=True)
@click.option("--by-signature", is_flag=True, help="Group by error signature.")
@click.option("--json", "as_json", is_flag=True, help="Print rows as JSON (for scripts and dashboards).")
@click.pass_context
def list_cmd(ctx, service, env_name, limit, by_signature, as_json) -> None:
    """List recent crashes."""
    settings: CliSettings = ctx.obj["settings"]
    service = service or settings.service
    env_name = env_name or settings.env
    if not service or not env_name:
        raise click.ClickException("Pass --service and --env (or set them in bugtime.toml).")
    store = _store(settings)
    if as_json:
        rows = (store.list_signatures if by_signature else store.list_recent)(service, env_name, limit)
        click.echo(json.dumps(rows, default=str))
        return
    if by_signature:
        rows = store.list_signatures(service, env_name, limit)
        _table([[r.get("signature"), r.get("state"), r.get("count_total"), r.get("error_type"),
                 r.get("route"), r.get("last_seen"), r.get("latest_snapshot_id")] for r in rows],
               ["SIGNATURE", "STATE", "COUNT", "ERROR", "ROUTE", "LAST SEEN", "LATEST SNAPSHOT"])
    else:
        rows = store.list_recent(service, env_name, limit)
        _table([[r.get("snapshot_id"), r.get("captured_at"), r.get("error_type"), r.get("route"),
                 r.get("status"), r.get("signature")] for r in rows],
               ["SNAPSHOT", "CAPTURED", "ERROR", "ROUTE", "STATUS", "SIGNATURE"])


# ------------------------------------------------------------------- show

def _load(ctx, snapshot_id: str) -> tuple[dict, dict]:
    store = _store(ctx.obj["settings"])
    meta = store.get_meta(snapshot_id)
    if not meta or int(meta.get("expires_at", 0)) <= int(time.time()):
        raise click.ClickException(f"Snapshot {snapshot_id} not found or expired.")
    return meta, store.get_snapshot(meta)


@cli.command()
@click.argument("snapshot_id")
@click.option("--json", "as_json", is_flag=True, help="Print the full snapshot JSON.")
@click.pass_context
def show(ctx, snapshot_id: str, as_json: bool) -> None:
    """Show a snapshot: error, request summary, redaction manifest."""
    meta, snap = _load(ctx, snapshot_id)
    if as_json:
        click.echo(json.dumps(snap, indent=2))
        return
    err = snap["error"]
    click.echo(f"Snapshot   {snapshot_id}   ({meta.get('status')})")
    click.echo(f"Service    {snap['service']} / {snap['env']}   app {snap['app'].get('version')}")
    click.echo(f"Captured   {snap['captured_at']}   expires {time.strftime('%Y-%m-%d', time.gmtime(snap['expires_at']))}")
    click.echo(f"Route      {snap['request'].get('route')}")
    click.echo(f"Error      {err['type']}: {err.get('message')}")
    for f in err.get("frames", []):
        click.echo(f"             at {f['file']}:{f['line']} in {f['fn']}")
    click.echo(f"Runtime    {snap['runtime'].get('runtime')} {snap['runtime'].get('arch')} "
               f"fn={snap['runtime'].get('function')}")
    red = snap["redaction"]
    click.echo(f"Redaction  ruleset {red.get('ruleset_version')}  counts {red.get('counts')}")
    for f in red.get("fired", []):
        click.echo(f"             {f['action']:<9} {f['path']:<40} {f['rule']}")
    history = _store(ctx.obj["settings"]).replay_history(snapshot_id)
    for h in history:
        click.echo(f"Replay     {h['SK'].split('#')[1]} {h.get('user')}: {h.get('outcome')} {h.get('likely_causes', '')}")


@cli.command()
@click.argument("snapshot_id")
@click.option("--out", type=click.Path(dir_okay=False, path_type=Path), default=None)
@click.pass_context
def fetch(ctx, snapshot_id: str, out: Path | None) -> None:
    """Download a snapshot JSON (sanitized) to a file."""
    _, snap = _load(ctx, snapshot_id)
    out = out or ctx.obj["project_dir"] / ".bugtime" / snapshot_id / "snapshot.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(snap, indent=2), encoding="utf-8")
    click.echo(f"Wrote {out}")


# ----------------------------------------------------------------- replay

@cli.command()
@click.argument("snapshot_id")
@click.option("--function", "function_id", default=None, help="SAM logical ID of the function.")
@click.option("--template", type=click.Path(dir_okay=False, path_type=Path), default=None)
@click.option("--no-build", is_flag=True, help="Skip `sam build`.")
@click.option("--checkout", is_flag=True, help="Replay at the captured git commit (git worktree).")
@click.option("--dry-run", is_flag=True, help="Write workspace files and print commands only.")
@click.option("--snapshot-file", type=click.Path(exists=True, dir_okay=False, path_type=Path), default=None,
              help="Use a local snapshot JSON instead of downloading.")
@click.pass_context
def replay(ctx, snapshot_id, function_id, template, no_build, checkout, dry_run, snapshot_file) -> None:
    """Re-run a captured request on this machine and check the crash happens."""
    project_dir: Path = ctx.obj["project_dir"]
    settings: CliSettings = ctx.obj["settings"]
    if snapshot_file:
        snap = json.loads(snapshot_file.read_text(encoding="utf-8"))
    else:
        _, snap = _load(ctx, snapshot_id)

    local_sha = rp.git_sha(project_dir)
    cap_sha = rp.captured_sha(snap)
    if checkout and cap_sha:
        project_dir = rp.checkout_worktree(project_dir, cap_sha)
        local_sha = cap_sha
        click.echo(f"Using worktree at {cap_sha}: {project_dir}")
    elif cap_sha and local_sha and not cap_sha.startswith(local_sha) and not local_sha.startswith(cap_sha):
        click.secho(f"Warning: snapshot is from {cap_sha}, you are on {local_sha}. Use --checkout to match.",
                    fg="yellow")

    template = template or rp.find_template(project_dir)
    functions_map = {}
    if (project_dir / "bugtime.toml").is_file():
        functions_map = load_config(project_dir / "bugtime.toml", environ={}).functions
    try:
        fn = rp.resolve_function(snap, functions_map, template, function_id)
    except ValueError as e:
        raise click.ClickException(str(e)) from e

    plan = rp.build_plan(snap, project_dir, fn, template, build=not no_build)
    missing = plan.missing_env
    click.echo(f"Workspace  {plan.workdir}")
    if missing:
        click.secho(f"Env vars with no local value (set in .bugtime/env.local.json): {', '.join(missing)}",
                    fg="yellow")
    for cmd in plan.commands:
        click.echo("$ " + " ".join(cmd))
    if dry_run:
        return

    if not shutil.which("sam"):
        raise click.ClickException("SAM CLI not found. Install it (see docs/AWS_SETUP.md) or use --dry-run.")
    click.echo("Running... (first run pulls the Lambda build image, can take a few minutes)")
    code, log = rp.run_plan(plan)
    build_failed = not no_build and "Build Failed" in log
    observed = rp.parse_observed(log, snap["request"].get("route"))
    result = rp.verdict(snap, observed, local_sha=local_sha, missing_env=missing, build_failed=build_failed)

    colour = {"reproduced": "green", "different_error": "yellow"}.get(result["outcome"], "red")
    click.secho(f"\nResult: {result['outcome'].upper()}", fg=colour, bold=True)
    click.echo(f"  expected {snap['error']['type']} [{result['expected_signature']}]")
    click.echo(f"  observed {result['observed_error']} [{result['observed_signature']}]")
    if result["likely_causes"]:
        click.echo(f"  likely causes: {', '.join(result['likely_causes'])}")
    click.echo(f"  full log: {plan.workdir / 'replay.log'}")

    if not snapshot_file and settings.table:
        try:
            ident = _session(settings).client("sts").get_caller_identity()["Arn"].rsplit("/", 1)[-1]
            _store(settings).put_replay_result(snapshot_id, result, int(snap["expires_at"]), ident)
        except Exception as e:  # noqa: BLE001 - recording the result is best effort
            click.secho(f"(could not record replay result: {type(e).__name__})", fg="yellow")
    sys.exit(0 if result["outcome"] == "reproduced" else 2)


# ------------------------------------------------------------- test add

@cli.group()
def test() -> None:
    """Regression tests from snapshots."""


_TEST_TEMPLATE = '''"""Regression tests generated by `bugtime test add`. Each JSON here is a sanitized snapshot."""
import pathlib

import pytest

from bugtime.testing import invoke, load_event
from {module} import {attr} as handler

SNAPSHOTS = sorted(pathlib.Path(__file__).parent.glob("*.json"))


@pytest.mark.parametrize("snapshot", SNAPSHOTS, ids=lambda p: p.stem)
def test_snapshot_no_longer_crashes(snapshot):
    invoke(handler, load_event(snapshot))
'''


@test.command("add")
@click.argument("snapshot_id")
@click.option("--dir", "target", type=click.Path(file_okay=False, path_type=Path),
              default=Path("tests/bugtime"), show_default=True)
@click.option("--handler", "handler_ref", default="app:handler", show_default=True,
              help="module:function of the Lambda handler.")
@click.option("--snapshot-file", type=click.Path(exists=True, dir_okay=False, path_type=Path), default=None)
@click.pass_context
def test_add(ctx, snapshot_id, target, handler_ref, snapshot_file) -> None:
    """Save a snapshot as a regression test fixture."""
    snap = (json.loads(snapshot_file.read_text(encoding="utf-8")) if snapshot_file
            else _load(ctx, snapshot_id)[1])
    target = target if target.is_absolute() else ctx.obj["project_dir"] / target
    target.mkdir(parents=True, exist_ok=True)
    (target / f"{snap['snapshot_id']}.json").write_text(json.dumps(snap, indent=2), encoding="utf-8")
    test_file = target / "test_bugtime_snapshots.py"
    if not test_file.exists():
        module, _, attr = handler_ref.partition(":")
        test_file.write_text(_TEST_TEMPLATE.format(module=module, attr=attr or "handler"), encoding="utf-8")
    click.echo(f"Added {target / (snap['snapshot_id'] + '.json')}")


# ---------------------------------------------------------------- rules

@cli.group()
def rules() -> None:
    """Redaction rules (for privacy reviewers)."""


@rules.command("test")
@click.argument("payload", type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.option("--safe-field", multiple=True, help="Extra safe field pattern (repeatable).")
@click.option("--event", "is_event", is_flag=True, help="PAYLOAD is a full Lambda event, not a JSON body.")
@click.pass_context
def rules_test(ctx, payload: Path, safe_field: tuple[str, ...], is_event: bool) -> None:
    """Show what redaction does to a sample payload. Runs offline."""
    data = json.loads(payload.read_text(encoding="utf-8"))
    project_dir: Path = ctx.obj["project_dir"]
    safe = list(safe_field)
    if (project_dir / "bugtime.toml").is_file():
        safe += list(load_config(project_dir / "bugtime.toml", environ={}).safe_fields)
    event = data if is_event else {
        "version": "2.0", "routeKey": "POST /sample", "rawPath": "/sample",
        "headers": {"content-type": "application/json"},
        "requestContext": {"http": {"method": "POST", "path": "/sample"}},
        "body": json.dumps(data), "isBase64Encoded": False,
    }
    redactor = Redactor(b"bugtime-rules-test", safe)
    out = redactor.redact_event(event)
    manifest = redactor.manifest()
    click.echo("== Redacted ==")
    shown = json.loads(out["body"]) if not is_event and out.get("body") else out
    click.echo(json.dumps(shown, indent=2, ensure_ascii=False))
    click.echo("\n== Rules fired ==")
    for f in manifest["fired"]:
        click.echo(f"  {f['action']:<9} {f['path']:<40} {f['rule']} x{f['count']}")
    leftovers = rescan({"request": {"event": out}, "redaction": manifest})
    click.echo("\n== Re-scan ==")
    click.echo("  clean" if not leftovers else f"  PII left at: {leftovers}")


def main() -> None:
    cli(prog_name="bugtime")


if __name__ == "__main__":
    main()
