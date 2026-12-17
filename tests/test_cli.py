import json

import pytest
from click.testing import CliRunner
from conftest import BUCKET, FakeContext, apigw_v2_event

from bugtime.capture import Capturer, capture
from bugtime.cli import replay as rp
from bugtime.cli.main import cli
from bugtime.core.config import Config


@pytest.fixture
def snapshot():
    class Up:
        snap = None

        def put(self, key, body, tags):
            import gzip

            Up.snap = json.loads(gzip.decompress(body))

    cfg = Config(service="orders-api", env="test", bucket=BUCKET, salt="s", app_version="git:abc1234",
                 env_allowlist=("STAGE",))
    cap = Capturer(cfg, uploader=Up(), environ={"STAGE": "test", "DB_URL": "x", "AWS_REGION": "r"})

    def crash(event, context):
        raise ValueError("bad phone")

    with pytest.raises(ValueError):
        capture(crash, capturer=cap)(apigw_v2_event('{"phone": "+91 98765 43210"}'), FakeContext())
    return Up.snap


TEMPLATE = """AWSTemplateFormatVersion: '2010-09-09'
Transform: AWS::Serverless-2016-10-31
Resources:
  OrdersFunction:
    Type: AWS::Serverless::Function
    Properties:
      Handler: app.handler
  OrdersApi:
    Type: AWS::Serverless::HttpApi
"""


def test_workspace_and_function_mapping(tmp_path, snapshot):
    (tmp_path / "template.yaml").write_text(TEMPLATE, encoding="utf-8")
    assert rp.template_functions(tmp_path / "template.yaml") == ["OrdersFunction"]
    fn = rp.resolve_function(snapshot, {}, tmp_path / "template.yaml", None)
    assert fn == "OrdersFunction"

    plan = rp.build_plan(snapshot, tmp_path, fn, tmp_path / "template.yaml")
    env = json.loads(plan.env_path.read_text())["Parameters"]
    assert env["BUGTIME_MODE"] == "replay" and env["STAGE"] == "test"
    assert json.loads(plan.event_path.read_text())["routeKey"] == "POST /orders"
    assert plan.commands[-1][1:4] == ["local", "invoke", "OrdersFunction"]
    _, _, _, missing = rp.write_workspace(snapshot, tmp_path)
    assert missing == ["DB_URL"]


def test_verdict_from_marker_and_lambda_error(snapshot):
    marker = "START\nBUGTIME_REPLAY_RESULT " + json.dumps(
        {"error_type": "ValueError", "signature": snapshot["signature"]}) + "\nEND"
    observed = rp.parse_observed(marker, snapshot["request"]["route"])
    assert rp.verdict(snapshot, observed, local_sha="abc1234", missing_env=[])["outcome"] == "reproduced"

    lambda_err = json.dumps({"errorType": "TypeError", "errorMessage": "x",
                             "stackTrace": ['  File "/var/task/app.py", line 3, in handler\n']})
    observed = rp.parse_observed(lambda_err, snapshot["request"]["route"])
    v = rp.verdict(snapshot, observed, local_sha="def5678", missing_env=["DB_URL"])
    assert v["outcome"] == "different_error"
    assert {"version_mismatch", "missing_env"} <= set(v["likely_causes"])

    v = rp.verdict(snapshot, None, local_sha=None, missing_env=[])
    assert v["outcome"] == "no_error"


def test_replay_dry_run_from_file(tmp_path, snapshot):
    (tmp_path / "template.yaml").write_text(TEMPLATE, encoding="utf-8")
    snap_file = tmp_path / "snap.json"
    snap_file.write_text(json.dumps(snapshot), encoding="utf-8")
    result = CliRunner().invoke(cli, ["--project-dir", str(tmp_path), "replay", snapshot["snapshot_id"],
                                      "--snapshot-file", str(snap_file), "--dry-run"])
    assert result.exit_code == 0, result.output
    assert "sam" in result.output and "OrdersFunction" in result.output


def test_test_add_writes_fixture_and_test(tmp_path, snapshot):
    snap_file = tmp_path / "snap.json"
    snap_file.write_text(json.dumps(snapshot), encoding="utf-8")
    result = CliRunner().invoke(cli, ["--project-dir", str(tmp_path), "test", "add", snapshot["snapshot_id"],
                                      "--snapshot-file", str(snap_file), "--handler", "app:handler"])
    assert result.exit_code == 0, result.output
    assert (tmp_path / "tests/bugtime" / f"{snapshot['snapshot_id']}.json").is_file()
    assert "from app import handler" in (tmp_path / "tests/bugtime/test_bugtime_snapshots.py").read_text()


def test_list_json_output(tmp_path, monkeypatch):
    class FakeStore:
        def list_recent(self, service, env, limit):
            return [{"snapshot_id": "S1", "error_type": "KeyError", "route": "POST /orders",
                     "status": "new", "signature": "abc", "expires_at": 9999999999}]

        def list_signatures(self, service, env, limit):
            return [{"signature": "abc", "state": "open", "count_total": 3}]

    monkeypatch.setattr("bugtime.cli.main._store", lambda settings: FakeStore())
    monkeypatch.setenv("BUGTIME_TABLE", "bugtime")
    for args, key in (([], "snapshot_id"), (["--by-signature"], "count_total")):
        result = CliRunner().invoke(cli, ["--project-dir", str(tmp_path), "list", "--service", "orders-api",
                                          "--env", "prod", "--json", *args])
        assert result.exit_code == 0, result.output
        assert json.loads(result.output)[0][key] in ("S1", 3)


def test_rules_test_command(tmp_path):
    payload = tmp_path / "p.json"
    payload.write_text(json.dumps({"email": "priya@gmail.com", "status": "PAID"}), encoding="utf-8")
    result = CliRunner().invoke(cli, ["--project-dir", str(tmp_path), "rules", "test", str(payload),
                                      "--safe-field", "status"])
    assert result.exit_code == 0, result.output
    assert "priya@gmail.com" not in result.output and '"PAID"' in result.output and "clean" in result.output
