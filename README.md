# Bug Time Machine

When a request fails in production, capture a **sanitized** snapshot of it. One command on a
developer's laptop replays that snapshot against a local copy of the app and shows the same crash.
Personal data is masked inside the app before anything is stored.

- Design: [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md)
- First time on AWS? [`docs/AWS_SETUP.md`](docs/AWS_SETUP.md) — account → deploy → replay, step by step.

# What's in here

```
src/bugtime/
  core/        redaction engine, shape-preserving fakes, PII detection, signatures,
               snapshot schema, DynamoDB key layout, config        (shared by everything)
  capture/     @bugtime.capture decorator + ASGI middleware, S3 uploader   (runs in your Lambda)
  indexer/     Lambda: validate -> PII re-scan -> dedupe/cap -> DynamoDB -> SNS alert
  cli/         `bugtime` CLI: init, doctor, list, show, fetch, replay, test add, rules test
  testing.py   helpers for regression tests built from snapshots
infra/         AWS CDK stack: KMS, S3, DynamoDB, SQS+DLQ, indexer, SNS, IAM policies, alarms
examples/sample-app/   SAM app with three planted bugs (KeyError, ValueError, ZeroDivisionError)
scripts/       deploy.ps1, trigger-bugs.ps1, destroy.ps1, vendor_sample.py
dashboard/     zero-dependency web dashboard (inbox, snapshot + replay, replays, privacy ledger)
               [dashboard/README.md](dashboard/README.md)
tests/         48 offline tests (moto fakes AWS; no account needed)
```

## Dashboard (local demo)

```powershell
uv run python dashboard/server.py     # http://localhost:5173 — no install, no build step
```

Open the crash inbox, inspect a sanitized snapshot with inline redaction marks, and run the
replay flow. Today the local server serves a mock API built from real `bugtime` snapshots; see
[dashboard/README.md](dashboard/README.md) for what is simulated and how to point it at API Gateway.

![Dashboard](dashboard/preview.png)

## Run the tests (no AWS account needed)

```powershell
uv sync --group dev
uv run pytest
```

Covers: zero personal data leaks on an Indian + global PII corpus, shape preservation
(Luhn/Verhoeff-valid fakes), fail-open capture, < 0.5 ms normal-path overhead, indexer
dedupe/quarantine against moto S3/DynamoDB, CLI replay planning, and an end-to-end
capture → redact → replay check that all three sample bugs reproduce.

## Deploy to AWS

```powershell
.\scripts\deploy.ps1 -AwsProfile bugtime -Region ap-south-1 -AlertEmail you@example.com
.\scripts\trigger-bugs.ps1 -AwsProfile bugtime
cd examples\sample-app
uv run bugtime list
uv run bugtime replay <SNAPSHOT_ID>
```

## Use it in your app

```python
import bugtime

@bugtime.capture
def handler(event, context):
    ...
```

Plus a `bugtime.toml` and four env vars + one IAM policy on the function — see
[AWS_SETUP.md §11](docs/AWS_SETUP.md#11-connect-your-own-lambda-app).

## Privacy model (short)

1. Secrets (auth headers, cookies, tokens, passwords, CVV/OTP/PIN) are **dropped**.
2. Everything not on an allow-list is **replaced by a fake of the same shape** — same length,
   character classes, separators; cards stay Luhn-valid, Aadhaar stays Verhoeff-valid; the same
   real value always maps to the same fake inside a snapshot.
3. Booleans, nulls and short numbers (< 7 digits) are kept so logic like `100 / qty` still fails.
4. The indexer re-scans every stored snapshot and **quarantines** any that still match a
   personal-data pattern, then alerts.
5. S3 + DynamoDB are KMS-encrypted; the app role can only write, developers can only read;
   snapshots expire after 7 days (S3 lifecycle + DynamoDB TTL).
