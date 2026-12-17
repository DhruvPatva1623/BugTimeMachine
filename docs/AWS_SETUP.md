# AWS setup guide (first time on AWS)

This guide takes you from "no AWS account" to "a production crash replayed on my laptop".
Everything is scripted. You type about 10 commands. Windows, PowerShell.

Time: ~45 minutes the first time (most of it is account setup and waiting for deploys).
Cost: about **$1.50–3 / month** while idle (KMS key $1, Secrets Manager $0.40, the rest is
pennies at demo volume and mostly inside the AWS Free Tier). Set a budget alert in step 2.

---

## How the pieces connect (plain words)

```
Your Lambda app ──(1 upload, only when a request fails)──▶ S3 bucket "snapshots/"
                                                              │ "new file" event
                                                              ▼
                                                           SQS queue ──▶ Indexer Lambda
                                                                          │        │
                                                          DynamoDB table ◀┘        └▶ SNS ──▶ your email
                                                                ▲
Your laptop: `bugtime list / replay` ──reads (your login)──────┘ + downloads from S3
             └▶ SAM CLI runs the same Lambda code in Docker/Finch with the recorded request
```

| AWS service | What it does here | Analogy |
|---|---|---|
| **Lambda** | Runs your app code (and the indexer) | A function that runs when called |
| **S3** | Stores snapshot files, deletes them after 7 days | A hard drive in the cloud |
| **DynamoDB** | Index: which crashes exist, grouped by bug | A fast lookup table |
| **SQS** | Queue between S3 and the indexer, retries failures | A to-do list |
| **SNS** | Sends alert emails | A mailing list |
| **KMS** | Encryption key for S3 and DynamoDB | The lock on the drive |
| **Secrets Manager** | Holds the redaction salt | A password vault |
| **IAM** | Who may do what (app can only *write*, devs can only *read*) | Door badges |
| **CloudWatch** | Logs, metrics, alarms | The dashboard and smoke alarm |
| **CloudFormation / CDK** | Creates all of the above from code (`infra/`) | A recipe instead of clicking |

You never create these by hand. `scripts\deploy.ps1` does it.

---

## 1. Create an AWS account

1. Go to <https://aws.amazon.com> → **Create an AWS Account**. A card is required; you won't be
   charged beyond what you use.
2. Sign in as the **root user** (the email you signed up with).
3. Top-right menu → **Security credentials** → **Assign MFA device**. Use an authenticator app.
   The root user is all-powerful; after this guide you will not use it day to day.

## 2. Set a budget alert (do this before anything else)

Console search bar → **Budgets** → **Create budget** → **Use a template** →
**Monthly cost budget** → amount **$5** → your email → **Create**.
You get an email if spend passes 85% / 100%.

## 3. Choose a region

Use **Asia Pacific (Mumbai) `ap-south-1`** (data stays in India, fits DPDP Act guidance).
Select it in the console's top-right region menu. The scripts default to it.

## 4. Create your everyday login (IAM Identity Center)

Root is for emergencies. Make a normal user with single sign-on:

1. Console search → **IAM Identity Center** → **Enable** (choose ap-south-1 if asked).
2. **Users** → **Add user** → your name and email → follow the email to set a password + MFA.
3. **Permission sets** → **Create permission set** → **Predefined** → **AdministratorAccess** → Create.
   (Admin is needed to *deploy* the stack. Teammates who only replay get a smaller set, see step 10.)
4. **AWS accounts** → tick your account → **Assign users or groups** → your user →
   **AdministratorAccess** → Submit.
5. On the IAM Identity Center **Dashboard**, copy the **AWS access portal URL**
   (looks like `https://d-xxxxxxxxxx.awsapps.com/start`). You need it in step 6.

## 5. Install the tools (one time)

Open **PowerShell** and run:

```powershell
winget install Amazon.AWSCLI
winget install Amazon.SAM-CLI
winget install OpenJS.NodeJS.LTS
winget install astral-sh.uv
```

You already have **Docker Desktop** (SAM uses it to run Lambda locally). Start it now.
Finch works too: `winget install Amazon.Finch` (it uses WSL2 on Windows).

**Close and reopen PowerShell** so the new commands are on PATH, then check:

```powershell
aws --version ; sam --version ; node --version ; uv --version ; docker version
```

## 6. Connect the AWS CLI to your account

```powershell
aws configure sso
```

Answer the prompts:

| Prompt | Answer |
|---|---|
| SSO session name | `bugtime` |
| SSO start URL | the access portal URL from step 4.5 |
| SSO region | `ap-south-1` (where you enabled Identity Center) |
| SSO registration scopes | press Enter (default) |
| *(browser opens)* | sign in, click **Allow** |
| Account / role | pick your account and **AdministratorAccess** |
| Default client Region | `ap-south-1` |
| CLI default output format | `json` |
| Profile name | `bugtime` |

Test it:

```powershell
aws sts get-caller-identity --profile bugtime
```

You should see your account ID. Logins last ~8–12 hours; when they expire run
`aws sso login --profile bugtime`.

## 7. Deploy

From the project folder:

```powershell
cd C:\bugtime
.\scripts\deploy.ps1 -AwsProfile bugtime -Region ap-south-1 -AlertEmail you@example.com
```

(If Windows says scripts are disabled:
`powershell -ExecutionPolicy Bypass -File .\scripts\deploy.ps1 -AwsProfile bugtime -AlertEmail you@example.com`)

What it does:
1. Checks you are logged in.
2. `cdk bootstrap` — one-time setup CDK needs in each account/region.
3. `cdk deploy BugtimeStack` — creates the bucket, table, key, queue, indexer, alarms (3–6 min).
4. Builds and deploys the **sample app** (`bugtime-sample` stack) with three planted bugs.
5. Runs `bugtime init` so the CLI knows your table and bucket.

Then **open your email and click "Confirm subscription"** from AWS Notifications.

## 8. Make it crash

```powershell
.\scripts\trigger-bugs.ps1 -AwsProfile bugtime
```

Within ~10 seconds you get emails like:

```
New crash in sample-orders (demo)
Error:     KeyError
Route:     POST /orders
Where:     app.py:create_order:20
Snapshot:  01JFQ7Z8K3M9X2V4T6R0N5B1CD

Reproduce: bugtime replay 01JFQ7Z8K3M9X2V4T6R0N5B1CD
```

## 9. Replay on your laptop

```powershell
cd examples\sample-app
uv run bugtime doctor                 # checks login, SAM, Docker
uv run bugtime list                   # recent crashes
uv run bugtime list --by-signature    # grouped by bug
uv run bugtime show <SNAPSHOT_ID>     # what was redacted
uv run bugtime replay <SNAPSHOT_ID>   # runs it locally -> "Result: REPRODUCED"
```

The first replay downloads the Lambda image (a few minutes). After fixing the bug:

```powershell
uv run bugtime test add <SNAPSHOT_ID> --handler app:handler
```

turns the snapshot into a pytest regression test.

## 10. Give teammates replay access (no admin)

1. IAM Identity Center → **Permission sets** → **Create** → **Custom permission set** →
   **Customer managed policies** → name: `BugtimeDeveloper-ap-south-1` → Create.
2. Assign that permission set to the teammate's user on your account.
3. They run step 5, step 6 (choosing that permission set), then
   `uv run bugtime init --stack BugtimeStack --profile <their profile>`.

They can list, download and replay snapshots. They cannot delete them, change the bucket or read
quarantined data.

## 11. Connect your own Lambda app

1. **Add the library.** Until it is published, copy it in like the sample does
   (`scripts\vendor_sample.py` shows how) or `pip install` it from a private index.
2. **Wrap the handler:**
   ```python
   import bugtime

   @bugtime.capture
   def handler(event, context):
       ...
   ```
   FastAPI behind Mangum: `app.add_middleware(bugtime.CaptureMiddleware)`.
3. **Add `bugtime.toml`** next to your handler (see `examples/sample-app/src/bugtime.toml`):
   service name, env, retention, `safe_fields` for enum-like values your code branches on.
4. **In your SAM/CloudFormation template**, add to the function:
   ```yaml
   Policies:
     - <CapturePolicyArn output of BugtimeStack>
   Environment:
     Variables:
       BUGTIME_BUCKET: <BucketName output>
       BUGTIME_KMS_KEY_ID: <KmsKeyArn output>
       BUGTIME_SALT_SECRET_ARN: <SaltSecretArn output>
       BUGTIME_APP_VERSION: git:<commit sha>   # lets replay warn about version mismatch
       BUGTIME_MODE: capture
   ```
   Outputs are in `.bugtime\stack-outputs.json` after deploy, or in the CloudFormation console.
5. Deploy your app as usual. Nothing else changes; normal requests pay < 0.5 ms.

Check what redaction will do to your real payloads before going live:
```powershell
uv run bugtime rules test my-sample-body.json
```

## 12. Where to look in the AWS console

| I want to see… | Console |
|---|---|
| Stored snapshots | S3 → bucket `bugtimestack-snapshots…` → `snapshots/` |
| The crash index | DynamoDB → Tables → `BugtimeStack-Index…` → Explore items |
| Indexer logs | CloudWatch → Log groups → `BugtimeStack-IndexerLogs…` |
| App capture log lines | CloudWatch → Log groups → `/aws/lambda/bugtime-sample-OrdersFunction…` → search `bugtime` |
| Alarms | CloudWatch → Alarms |
| Everything the stack created | CloudFormation → Stacks → `BugtimeStack` → Resources |
| Cost so far | Billing → Bills |

## 13. Troubleshooting

| Symptom | Fix |
|---|---|
| `The SSO session ... has expired` / `Token has expired` | `aws sso login --profile bugtime` |
| `'aws' is not recognized` after install | Close and reopen PowerShell |
| `running scripts is disabled on this system` | Use `powershell -ExecutionPolicy Bypass -File .\scripts\deploy.ps1 ...` |
| `This stack uses assets, so the toolkit stack must be deployed` | Bootstrap didn't run: `cd infra; npx aws-cdk@2 bootstrap` |
| `sam build` says Python 3.13 not found | Install Python 3.13 (`winget install Python.Python.3.13`) or use `sam build --use-container` |
| Replay: `Cannot connect to the Docker daemon` | Start Docker Desktop (or Finch: `finch vm start`) |
| No email after a crash | Confirm the SNS subscription email; check the indexer log group |
| `bugtime list` shows nothing | Wait ~10 s; check `bugtime doctor`; check `.bugtime\cli.json` points at the right table |
| Replay result `NO_ERROR` | See "likely causes" it prints: version mismatch (`--checkout`), env vars to set in `.bugtime\env.local.json`, or the bug depends on a database/API response (dependency stubs are phase 4) |
| Alarm "PII quarantined" | A snapshot still had personal data. Find the path in the alert, add a rule or `safe_fields` fix, redeploy |

## 14. Clean up

```powershell
.\scripts\destroy.ps1 -AwsProfile bugtime
```

Deletes both stacks and all stored snapshots (asks you to type `DELETE`).
The CDK bootstrap stack (`CDKToolkit`) stays; it costs ~nothing. Delete it in CloudFormation if
you are done with AWS entirely.
