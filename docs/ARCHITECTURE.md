# Bug Time Machine — Backend, Data & AWS Architecture Plan

Source: *PRD: Bug Time Machine* (Dec 9, 2026). Status: draft for team review. Date: 2026-12-17.

This plan turns the PRD into a buildable design: components, data flow, storage schemas, IAM and
security, replay mechanics, and a phased build order. Where the plan deviates from the PRD it says
so and why (see §12).

---

## 1. Decisions on PRD open questions (recommended)

| Open question | Recommendation | Why |
|---|---|---|
| Runtime/framework first | **Python 3.12/3.13 on AWS Lambda**, handler decorator + ASGI middleware (FastAPI via Mangum) + AWS Lambda Powertools resolver | One language for capture lib, CLI, indexer and infra (CDK Python). Shared redaction/schema code. |
| Dependency stubs in MVP? | **Request-only for MVP (phases 1–3); F8 in phase 4**, but design the snapshot schema with a `dependencies` section from day one | Keeps MVP small; schema won't need a breaking change later. |
| Demo app | **Sample SAM app with seeded bugs** (`examples/sample-app`) | Deterministic demo, measures the 80% reproduce metric. |
| Retention & PII categories | **7 days default**, configurable per service (1–30). Categories: email, phone, name, password/token/secret, card number, Aadhaar, PAN, UPI ID, IP address, free-text | DPDP Act fit: minimum data, short retention. Confirm with legal. |
| CLI language | **Python**, installed with `pipx` / `uv tool install bugtime` | Reuses `bugtime-core` (schema, redaction, stub matching). Single binary later via PyInstaller if needed. |

---

## 2. System overview

```
 ┌──────────── Customer app account ────────────┐   ┌──────────── Bug Time Machine (same or tooling account) ─────────────┐
 │ Lambda (app)                                 │   │                                                                     │
 │  └─ bugtime-capture (decorator/middleware)   │   │  S3  bugtime-snapshots-<acct>-<region>  (SSE-KMS, lifecycle)        │
 │      1. buffer request (normal path, ~0 ms)  │──▶│    │ ObjectCreated                                                  │
 │      2. on error: redact → gzip → PutObject  │   │    ▼                                                                │
 │      3. log {"bugtime":"captured", id}       │   │  SQS bugtime-index-queue (+ DLQ)                                    │
 └──────────────────────────────────────────────┘   │    ▼                                                                │
                                                    │  Lambda bugtime-indexer                                             │
                                                    │    • validate schema   • 2nd-pass PII scan (quarantine on hit)      │
                                                    │    • dedupe / daily cap • upsert DynamoDB (snapshot + signature)    │
                                                    │    • EMF metrics        • SNS notify on new/regressed signature     │
                                                    │    ▼                         ▼                                      │
                                                    │  DynamoDB bugtime (TTL)    SNS bugtime-alerts → email / Slack       │
                                                    │  CloudWatch: logs (7d), metrics, alarms, dashboard                  │
                                                    └─────────────────────────────────────────────────────────────────────┘
                                                                         ▲ IAM Identity Center role BugTimeDeveloper
 ┌──────────── Developer laptop ──────────────────────────────────────────┴──────────────────────────┐
 │ bugtime CLI: list / show / replay / test add                                                       │
 │   replay → DDB GetItem → S3 GetObject (KMS decrypt) → .bugtime/<id>/{event,env,stubs}.json         │
 │          → sam build → sam local invoke -e event.json (Finch or Docker) → compare signature        │
 │          → write ReplayResult to DDB                                                               │
 └────────────────────────────────────────────────────────────────────────────────────────────────────┘
```

Three zones, as in the PRD diagram: **in the app** (capture + redaction), **AWS storage and
monitoring** (S3, SQS, indexer, DynamoDB, CloudWatch, SNS), **developer laptop** (CLI, SAM CLI, Finch).

Key choice: **the app only writes to S3.** Everything else (index, grouping, dedupe, alerts) happens
in the indexer. The app role gets `s3:PutObject` on one prefix and `kms:GenerateDataKey` — it cannot
read, list or delete snapshots.

---

## 3. Capture library (`bugtime-capture`, F1, F7)

### 3.1 Integration points

```python
import bugtime

@bugtime.capture                  # plain Lambda handler
def handler(event, context): ...

app.add_middleware(bugtime.asgi.CaptureMiddleware)   # FastAPI/Starlette behind Mangum
```

Config: `bugtime.toml` bundled with the deployment package, read once per container, overridable by
env vars (`BUGTIME_ENABLED`, `BUGTIME_SAMPLE_RATE`, `BUGTIME_BUCKET`, ...). TOML rather than YAML
because Python reads it with the standard library (`tomllib`), so Lambda needs no extra dependency.

```toml
[bugtime]
service = "orders-api"
env = "prod"
retention_days = 7               # rounded up to 1/3/7/14/30 (one S3 lifecycle rule each)
sample_rate = 1.0                # fraction of failures captured
max_snapshot_bytes = 262144      # after redaction, before gzip
dedupe_window_seconds = 300      # one snapshot per signature per window
daily_cap = 1000                 # enforced by the indexer
capture_on_status = [500, 599]   # also capture handled 5xx, not only raised exceptions
env_allowlist = ["STAGE", "LOG_LEVEL"]

[bugtime.redaction]
safe_fields = ["status", "currency", "items[].sku", "*.type"]

[bugtime.functions]              # CLI: deployed function name -> SAM logical ID
"orders-api-CreateOrder" = "CreateOrderFunction"
```

### 3.2 What gets captured

| Section | Content | Source |
|---|---|---|
| `request` | Full Lambda event (API GW v1/v2, Function URL, ALB) — method, raw path, route template, query, headers, body (decoded if base64) | handler `event` |
| `error` | Exception type, message (pattern-redacted), stack frames as `file:function:line` only — **no locals** | `traceback` |
| `runtime` | function name/version/alias, runtime, architecture (x86_64/arm64), memory, timeout, region, layers | `context` + env |
| `app` | app version (`BUGTIME_APP_VERSION` or git SHA baked at build), bugtime lib version | config |
| `env` | Allow-listed env vars with values; all other env var **names only** | `os.environ` |
| `dependencies` | (phase 4) recorded outbound calls + responses | hooks |
| `redaction` | manifest of `{path, rule_id, action}` — never original values | redactor |

### 3.3 Hot-path rules (performance + reliability NFRs)

- **Normal request:** keep a reference to `event`, start a monotonic timer. No serialization, no
  copying, no network. Target < 0.2 ms.
- **Failure path:** sample check → in-container dedupe (LRU of signatures) → redact → size cap →
  gzip → `PutObject` with tight client timeouts (connect 300 ms, read 1 s, 1 retry) → log line →
  **re-raise the original exception unchanged**.
- **Skip capture** if `context.get_remaining_time_in_millis() < 1500`.
- **Fail open:** everything inside `try/except BaseException` → on internal error log one line
  (`bugtime_internal_error`), increment metric, continue. The host app must never see a bugtime error.
- **Fail closed on privacy:** if redaction itself raises, send a **metadata-only** snapshot (error +
  runtime, no request) rather than anything partially redacted.

### 3.4 Lambda async caveat

The PRD asks capture to "run asynchronously on failures". On Lambda, background threads freeze once
the handler returns, so true async needs a **Lambda extension**. Plan:

- **MVP:** synchronous upload in the error path only (adds ~30–100 ms to a request that already
  failed; normal requests unaffected — the < 5 ms NFR is about normal requests).
- **Phase 3+:** optional `bugtime-extension` Lambda layer (external extension) — the library writes
  the gzip to `/tmp/bugtime/` and the extension uploads after the response is sent.

---

## 4. Redaction engine (`bugtime-core.redact`, F2)

Runs in-process, before anything is written to disk, logs or network.

### 4.1 Pipeline

1. **Drop secrets entirely:** headers `authorization`, `proxy-authorization`, `cookie`, `set-cookie`,
   `x-api-key`, `x-amz-security-token`, any header/field matching `*token*`, `*secret*`,
   `*password*`, `*apikey*`. Recorded in manifest as `action: dropped`.
2. **Allow-list pass:** keep as-is — method, route template, content-type, accept, user-agent family
   (truncated), error type, plus `safe_fields` from config.
3. **Name rules:** key names (case/sep-insensitive: `email`, `e_mail`, `phone`, `mobile`, `name`,
   `first_name`, `address`, `dob`, `aadhaar`, `pan`, `upi`, `card`, `cvv`, `ip`, …) → fake.
4. **Value pattern rules** on every remaining string (also on exception message and query string):
   email, phone (E.164 + Indian 10-digit), card (13–19 digits + Luhn), Aadhaar (12 digits + Verhoeff),
   PAN (`[A-Z]{5}[0-9]{4}[A-Z]`), UPI (`handle@psp`), IPv4/IPv6, JWT (`eyJ…`).
5. **Default for unknown fields (allow-list-first):**
   - strings → shape-preserving fake;
   - booleans, null → kept;
   - numbers → kept if < 7 digits and key not sensitive, else shape-preserving fake;
   - arrays/objects → recurse, **lengths and key order preserved**.
6. **Raw path:** `/users/alice@x.com/orders` → value-pattern redacted; route template stored separately.
7. **Non-JSON bodies:** form-encoded → parse and treat as JSON; multipart → keep part names, content
   types and sizes, drop file bytes; other text → pattern scan; binary → drop, keep length.

### 4.2 Shape-preserving, consistent fakes

`fake = generate(kind, shape, seed=HMAC_SHA256(service_salt, original))`

- Same input → same fake **within a snapshot** (so `user.email == billing.email` stays true) and
  across snapshots for the same salt.
- Digits → digits, letters → letters (case kept), separators kept, length kept.
- Checksummed kinds stay **valid**: fake cards pass Luhn, fake Aadhaar passes Verhoeff, fake emails
  keep `local@domain.tld` structure with `example.*` domains. A crash caused by validation logic
  still reproduces.
- `service_salt` lives in SSM Parameter Store (SecureString), loaded once at cold start; rotation
  breaks cross-snapshot consistency only, which is acceptable.

### 4.3 Manifest (audit, PRD "Audit")

```json
"redaction": {
  "ruleset_version": "2026.12.1",
  "fired": [
    {"path": "headers.authorization", "rule": "secret.header", "action": "dropped"},
    {"path": "body.customer.email",   "rule": "name.email",    "action": "faked", "kind": "email"},
    {"path": "body.note",             "rule": "pattern.phone_in", "action": "faked", "kind": "phone"}
  ],
  "counts": {"dropped": 1, "faked": 2, "kept_allowlisted": 7}
}
```

### 4.4 Privacy reviewer workflow

Rules live in the repo (`bugtime.yaml` + built-in ruleset versioned in `bugtime-core`). Adding a rule
is a PR. `bugtime rules test samples.json` shows what fires on a sample payload, offline.

---

## 5. Snapshot format (S3 object)

Gzipped JSON, schema-versioned, validated by the indexer and CLI with a shared JSON Schema.

```json
{
  "schema_version": 1,
  "snapshot_id": "01JFQ7Z8K3M9X2V4T6R0N5B1CD",
  "captured_at": "2026-12-17T08:41:22.318Z",
  "service": "orders-api", "env": "prod",
  "signature": "a3f9c2e17b04d5e8",
  "app":     {"version": "git:4e1b9c2", "bugtime_lib": "0.3.0"},
  "runtime": {"function": "orders-api-CreateOrder", "fn_version": "$LATEST", "runtime": "python3.13",
              "arch": "arm64", "memory_mb": 512, "timeout_s": 15, "region": "ap-south-1"},
  "request": {"event_type": "apigw_v2", "route": "POST /orders", "event": { "...redacted event..." }},
  "error":   {"type": "KeyError", "message": "'shipping_address'",
              "frames": [{"file": "app/orders.py", "fn": "create_order", "line": 88}],
              "handled_status": null},
  "env":     {"values": {"STAGE": "prod"}, "names_only": ["DB_URL", "STRIPE_KEY"]},
  "dependencies": [],
  "redaction": { "...manifest..." }
}
```

- **ID:** ULID (time-sortable, URL-safe, no PII).
- **Error signature:** `sha256(error.type + top 5 in-app frames as file:function + route template)[:16]`.
  Line numbers excluded so a signature survives unrelated edits.
- **S3 key:** `snapshots/{service}/{env}/{yyyy}/{mm}/{dd}/{snapshot_id}.json.gz`
- **Object tags:** `retention=7d` (drives lifecycle), `service=orders-api`.
- **Size:** capped at `max_snapshot_bytes` pre-gzip; oversize bodies truncated with
  `"truncated": true` marker in manifest.

---

## 6. Storage: S3 (F3)

| Setting | Value | Reason |
|---|---|---|
| Bucket | `bugtime-snapshots-{account}-{region}` | One per account/region. |
| Encryption | SSE-KMS with customer-managed key `alias/bugtime`, **S3 Bucket Key on** | PRD requirement; bucket key cuts KMS request cost. |
| Block Public Access | All four on | — |
| Object Ownership | Bucket owner enforced (ACLs off) | — |
| Versioning | **Off** | Keys are unique/immutable; versioning would keep "deleted" data around past retention. |
| Lifecycle | One rule per retention tag: `retention=7d` → expire after 7 days; `quarantine/` → 1 day; abort incomplete multipart after 1 day | Retention requirement. |
| Bucket policy | Deny if `aws:SecureTransport=false`; deny `PutObject` unless `s3:x-amz-server-side-encryption-aws-kms-key-id` = bugtime key; restrict principals to app roles (write) / indexer + developer roles (read) | Defense in depth beyond IAM. |
| Event notification | `ObjectCreated` on `snapshots/` → SQS `bugtime-index-queue` | Decouples indexing, gives retries + DLQ. |
| Access logging | CloudTrail **data events** for `GetObject` on this bucket | Who replayed which snapshot (privacy audit). |

**Retention honesty:** S3 lifecycle and DynamoDB TTL are asynchronous. Objects become *eligible* at
7 days and are usually removed within ~1–2 days after. The CLI and indexer treat `expires_at < now`
as gone. Document this window for the privacy reviewer.

---

## 7. Database: DynamoDB single table (F3, F6)

Table `bugtime`, on-demand billing, SSE with the same KMS key, TTL attribute `expires_at`
(epoch seconds). The index holds **only non-PII fields** (IDs, signature, route template, error
type, counts) — so PITR can stay on without extending personal-data retention.

### 7.1 Access patterns

| # | Pattern | Key / index |
|---|---|---|
| A1 | Get snapshot metadata by ID (CLI replay/show) | `PK=SNAP#{id}`, `SK=META` |
| A2 | Recent crashes for a service/env, newest first (F6) | GSI1 `GSI1PK=SVC#{svc}#{env}`, `GSI1SK=TS#{iso}#{id}` |
| A3 | Crashes grouped by signature, ordered by last seen (F6) | `PK=SVC#{svc}#{env}`, `SK=SIG#{sig}` items; GSI2 `GSI2PK=SIGS#{svc}#{env}`, `GSI2SK={last_seen_iso}` |
| A4 | Snapshots for one signature | GSI3 `GSI3PK=SIG#{svc}#{env}#{sig}`, `GSI3SK=TS#{iso}` |
| A5 | Dedupe: was signature captured in last N seconds? | conditional `UpdateItem` on `SIG#` item (`last_captured_at < :cutoff`) |
| A6 | Daily cap per service | `PK=SVC#{svc}#{env}`, `SK=CAP#{yyyy-mm-dd}`, atomic `ADD count :1`, TTL 2 days |
| A7 | Replay history per snapshot | `PK=SNAP#{id}`, `SK=REPLAY#{iso}#{user}` |

### 7.2 Items

**Snapshot meta** (`SNAP#{id}` / `META`)
```
snapshot_id, service, env, signature, route, error_type, app_version, arch,
s3_key, size_bytes, redaction_counts, status (new|reproduced|not_reproducible),
captured_at, expires_at (TTL), GSI1PK/SK, GSI3PK/SK
```

**Signature group** (`SVC#{svc}#{env}` / `SIG#{sig}`)
```
signature, error_type, route, top_frame, first_seen, last_seen, last_captured_at,
count_total, count_captured, latest_snapshot_id, state (open|resolved|regressed),
expires_at = last_seen + retention, GSI2PK/SK
```

**Replay result** (`SNAP#{id}` / `REPLAY#{iso}#{user}`)
```
outcome (reproduced|different_error|no_error|setup_failed), observed_signature,
likely_causes [version_mismatch, unrecorded_dependency, missing_env, arch_mismatch],
cli_version, local_git_sha, duration_ms, expires_at
```

**Daily cap counter** (`SVC#{svc}#{env}` / `CAP#{date}`): `count`, `expires_at`.

---

## 8. Indexer service (`services/indexer`)

Lambda (Python, arm64), triggered by SQS batch (size 10, partial batch failure reporting), DLQ after
3 attempts, alarm on DLQ depth > 0.

Per object:
1. `GetObject` + gunzip; validate JSON Schema; reject → move to `invalid/` (1-day lifecycle), metric.
2. **Second-pass PII scan** with the same pattern detectors over all string values. Any hit →
   copy to `quarantine/`, delete original, metric `PiiQuarantined`, SNS alert to privacy channel.
   This is the safety net behind the "0 PII in audit sample" metric.
3. **Daily cap** (A6): over cap → delete object, metric `SnapshotsDropped{reason=cap}`.
4. **Dedupe** (A5): within window → delete object, increment `count_total` only.
5. `TransactWriteItems`: put snapshot meta + upsert signature group.
6. If signature is **new** or **regressed** (was `resolved`) → SNS `bugtime-alerts` with
   `service, env, error_type, route, snapshot_id` and the command `bugtime replay <id>`.
7. Emit EMF metrics: `SnapshotsIndexed`, `SnapshotsDropped{reason}`, `NewSignatures`, `PiiQuarantined`.

---

## 9. Observability & alerting (F6, PRD steps 3–4)

- **App log line** (structured JSON, emitted by capture lib): `{"bugtime":"captured","snapshot_id":"…","signature":"…"}`.
  Searchable in Logs Insights; PRD step 3 satisfied.
- **Alerts with snapshot ID:** CloudWatch alarm notifications cannot carry a per-event log field, so
  the **indexer publishes the SNS message** with the snapshot ID (PRD step 4). SNS → email and
  AWS Chatbot → Slack.
- **CloudWatch alarms:** capture-library internal errors > 0; indexer errors; DLQ depth; PII
  quarantine > 0 (page the privacy owner); daily cap reached.
- **Dashboard:** snapshots/day per service, drop reasons, new signatures, reproduce rate (from
  replay results), p99 capture overhead (EMF from capture lib, sampled).
- **Log retention:** bugtime log groups 7 days (match snapshot retention).

---

## 10. Replay CLI (`bugtime-cli`, F4, F5, F6)

Auth: developer's AWS profile via IAM Identity Center (`aws sso login`), role `BugTimeDeveloper`.
No bugtime server in the MVP — the CLI talks to DynamoDB and S3 directly.

| Command | Does |
|---|---|
| `bugtime list [--service] [--env] [--since 24h] [--by-signature]` | A2/A3 queries; table of crashes (F6) |
| `bugtime show <id>` | metadata, error, redaction manifest, replay history |
| `bugtime replay <id> [--mode invoke\|http] [--checkout] [--runtime finch\|docker]` | full replay (below) |
| `bugtime test add <id>` | writes `tests/bugtime/<id>.json` fixture + pytest plugin runs it as regression test |
| `bugtime rules test <file>` | runs redaction ruleset on a local sample (privacy reviewer) |
| `bugtime doctor` | checks AWS creds, SAM CLI, Finch/Docker, template mapping |

### 10.1 Replay sequence

1. `GetItem SNAP#{id}` → if missing/expired: "snapshot expired or not found".
2. `GetObject` (KMS decrypt via role) → validate schema version.
3. Write `.bugtime/<id>/event.json`, `env.json` (allow-listed values + `.bugtime/env.local.json`
   overrides for names-only vars), `stubs.json` (phase 4). `.bugtime/` added to `.gitignore`.
4. **Version check:** compare `app.version` with local `git rev-parse HEAD`. Mismatch → warn; with
   `--checkout`, create a `git worktree` at that SHA and replay there.
5. Map `runtime.function` → SAM logical ID via `bugtime.yaml` (`functions: {orders-api-CreateOrder: CreateOrderFunction}`).
6. `sam build` (cached), then:
   - **invoke mode (default):** `sam local invoke CreateOrderFunction -e event.json --env-vars env.json`
     — the exact redacted event, highest fidelity.
   - **http mode:** `sam local start-api`, then re-send method/path/headers/body over HTTP (PRD wording).
   Container runtime: Finch, fallback Docker. Use the snapshot's `arch` for the build image.
7. Parse output → compute observed signature → compare.
8. Print verdict: **Reproduced** / **Different error** / **No error** with likely causes
   (version mismatch, arch mismatch, env var missing, unrecorded dependency call, timeout).
9. `PutItem REPLAY#…` with outcome (feeds the 80% reproduce metric).

> **Spike item:** confirm the minimum SAM CLI version that supports Finch as container runtime on
> macOS/Linux/Windows (WSL2); if missing, point `DOCKER_HOST` at Finch's socket.

---

## 11. Dependency record/stub (F8, phase 4)

- **Record** (in app, only when `dependencies.record: true`): hook `botocore` event system
  (`before-send` / `after-call`) and HTTP clients (`urllib3`, `requests`, `httpx` transports). Keep an
  in-memory ring buffer per invocation: `{seq, kind, target, op, request_fingerprint, status,
  response_body (capped), latency_ms}`. Redaction runs **only on failure**, with the same engine.
  Normal-path cost budget: < 1 ms, bounded by `max_bytes`.
- **Replay:** CLI sets `BUGTIME_REPLAY_STUBS=/var/task/.bugtime/stubs.json`; the capture lib in replay
  mode serves responses matched by `(kind, target, op, fingerprint)` then by sequence. Unmatched call
  → raise `BugtimeUnrecordedCall` and report "likely cause: unrecorded dependency".
- **Later:** SQL drivers (psycopg, PyMySQL) via DB-API cursor wrapper.

---

## 12. Deviations from the PRD (flag for review)

1. **App writes only to S3; DynamoDB is written by the indexer.** PRD says capture sends to S3 and
   DynamoDB. Change gives least privilege (app can't read snapshots), one network call in the error
   path, and a central place for dedupe, caps and PII re-scan.
2. **Alert with snapshot ID comes from indexer → SNS**, not a raw CloudWatch alarm, because alarms
   can't carry per-event fields. CloudWatch still holds logs, metrics and health alarms.
3. **"Async capture" on Lambda requires an extension**; MVP uploads synchronously in the error path only.
4. **Handled 5xx responses** (frameworks that catch exceptions) are captured via `capture_on_status`,
   since they are not "unhandled errors".
5. **Retention is "eligible at 7 days, gone within ~2 more days"** because of lifecycle/TTL lag.

---

## 13. IAM & security

| Principal | Allowed | Explicitly not |
|---|---|---|
| App Lambda role (per service) | `s3:PutObject`, `s3:PutObjectTagging` on `snapshots/{service}/*`; `kms:GenerateDataKey` on bugtime key (encryption context `aws:s3:arn` scoped); `ssm:GetParameter` on salt | Get/List/Delete objects, `kms:Decrypt`, DynamoDB |
| Indexer role | `s3:GetObject/DeleteObject/PutObject` on bucket; `kms:Decrypt/GenerateDataKey`; DDB `PutItem/UpdateItem/TransactWriteItems`; `sns:Publish` | — |
| `BugTimeDeveloper` (Identity Center permission set, named users) | DDB `GetItem/Query` + `PutItem` (replay results); `s3:GetObject` on `snapshots/*`; `kms:Decrypt` | `quarantine/*`, delete, bucket config |
| `BugTimePrivacyReviewer` | read `quarantine/*`, read manifests, Macie findings | — |

- KMS key policy restricts use to the roles above; key rotation on.
- CloudTrail data events on the bucket and KMS → who accessed which snapshot.
- **Amazon Macie** scheduled job on a sample of `snapshots/` weekly → the "0 PII in audit sample" metric.
- Optional multi-account: central tooling-account bucket with bucket policy allowing `PutObject`
  from `aws:PrincipalOrgID = o-xxxx` app roles.

---

## 14. Infrastructure as code

AWS CDK (Python), one stack per account/region: `BugtimeStorageStack` (KMS, S3, DynamoDB, SQS+DLQ),
`BugtimeIndexerStack` (Lambda, SNS, alarms, dashboard), `BugtimeAccessStack` (IAM roles/policies,
Macie job). Customer apps attach the capture policy via an exported managed policy ARN and add the
`bugtime-capture` package (or layer) in their SAM template.

---

## 15. Repo layout

```
bugtime/
  packages/
    core/        # bugtime-core: schema, redaction, fakes, signature, stub matching
    capture/     # bugtime-capture: decorator, ASGI middleware, uploader, dependency hooks
    cli/         # bugtime-cli: list/show/replay/test/rules/doctor
  services/
    indexer/     # indexer Lambda
  infra/         # CDK app
  examples/
    sample-app/  # SAM app with seeded bugs for demo + reproduce-rate benchmark
  tests/
    pii_corpus/  # generated Indian + global PII samples for leak tests
  docs/ARCHITECTURE.md
```

---

## 16. Testing strategy (maps to success metrics)

| Metric | Test |
|---|---|
| 0 PII in snapshots | Property tests: Faker (en_IN + en_US) PII injected in random JSON shapes, headers, query, paths, exception messages → assert no original value or detector hit in output. Golden tests for each rule. Indexer re-scan + weekly Macie. |
| Shape preserved | For every fake: same type, length, charset class, checksum validity (Luhn/Verhoeff). |
| < 5 ms overhead | Load test sample app with/without capture (normal path), compare p50/p99 in CloudWatch. |
| Fail-open | Chaos tests: S3 timeout, KMS throttle, malformed config, redaction exception → host response identical to no-capture run. |
| ≥ 80% reproduced | Sample app with ~20 seeded bugs (request-only + dependency-driven); run capture → replay in CI; report rate. |
| < 10 min alert → replay | Timed demo script: trigger bug → SNS message → `bugtime replay` → crash. |

---

## 17. Cost sketch (per service, 1k captured failures/day, 50 KB avg)

S3 storage ~0.35 GB rolling → cents; PUT/GET requests → < $1/mo; KMS with bucket key → < $1/mo
plus $1/mo per key; DynamoDB on-demand → a few $/mo; indexer Lambda + SQS → < $1/mo; CloudWatch logs
at 7-day retention → usually the largest line item. Controls: sample rate, size cap, dedupe window,
daily cap.

---

## 18. Build phases (PRD phases, made concrete)

**Phase 1 — Capture & redact**
- `bugtime-core`: schema v1, redaction engine, fakes, signature, PII corpus tests.
- `bugtime-capture`: decorator, ASGI middleware, uploader, fail-open wrapper, config loader.
- Infra: KMS, S3 (policy, lifecycle), SQS+DLQ, DynamoDB, indexer v1 (validate, re-scan, write index).
- Sample app with seeded bugs deployed to a dev account.
- **Exit:** failing request in sample app → snapshot in S3 + index row, PII tests green.

**Phase 2 — Replay**
- CLI `show`, `replay` (invoke mode), `doctor`, `.bugtime/` workspace, version check, replay result write-back.
- Finch/SAM spike resolved; Windows via WSL2 verified.
- **Exit:** `bugtime replay <id>` reproduces request-only bugs on macOS, Linux, Windows.

**Phase 3 — Observe**
- Signature grouping, dedupe, daily cap, SNS alerts with replay command, CloudWatch alarms + dashboard.
- CLI `list --by-signature`, `test add`, `rules test`; http replay mode; optional upload extension.
- **Exit:** alert → local crash in < 10 min in a timed demo.

**Phase 4 — Fidelity**
- Dependency record/stub for botocore + HTTP clients; "likely cause" reporting.
- Small web dashboard: API Gateway HTTP API + Lambda (reads DynamoDB, presigned S3 URLs),
  static UI on S3 + CloudFront, auth via IAM Identity Center/Cognito.
- **Exit:** ≥ 80% reproduce rate on the seeded-bug benchmark.

---

## 19. Still open (needs the team)

- Single account vs central tooling account for snapshots.
- Legal confirmation of PII categories and the 7-day default under DPDP Act 2023.
- Whether `safe_fields` defaults should ship per framework (e.g. common e-commerce enums) to raise
  reproduce rate without weakening allow-list-first.
- Timeline and team size (PRD leaves unset).
