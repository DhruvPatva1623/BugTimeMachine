<#
.SYNOPSIS
  Deploy Bug Time Machine to AWS: the BugtimeStack (S3, DynamoDB, KMS, SQS, indexer, alarms)
  and, unless -SkipSample, the sample app with planted bugs.

.EXAMPLE
  .\scripts\deploy.ps1 -AwsProfile bugtime -Region ap-south-1 -AlertEmail you@example.com

  If Windows blocks the script:
  powershell -ExecutionPolicy Bypass -File .\scripts\deploy.ps1 -AwsProfile bugtime
#>
param(
    [string]$AwsProfile = "bugtime",
    [string]$Region = "ap-south-1",
    [string]$AlertEmail = "",
    [switch]$SkipSample,
    [switch]$Prod
)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot

function Require([string]$cmd, [string]$hint) {
    if (-not (Get-Command $cmd -ErrorAction SilentlyContinue)) { throw "'$cmd' not found. $hint" }
}
function Check([string]$what) {
    if ($LASTEXITCODE -ne 0) { throw "$what failed (exit $LASTEXITCODE)" }
}

Require aws "Install: winget install Amazon.AWSCLI  (then open a new terminal)"
Require npx "Install Node.js LTS: winget install OpenJS.NodeJS.LTS"
Require uv  "Install: winget install astral-sh.uv"

$env:AWS_PROFILE = $AwsProfile
$env:AWS_REGION = $Region
$env:AWS_DEFAULT_REGION = $Region
$env:CDK_DEFAULT_REGION = $Region

Write-Host "==> Checking AWS login (profile '$AwsProfile')" -ForegroundColor Cyan
$account = aws sts get-caller-identity --query Account --output text
if ($LASTEXITCODE -ne 0) { throw "Not logged in. Run: aws sso login --profile $AwsProfile" }
$env:CDK_DEFAULT_ACCOUNT = $account
Write-Host "    account $account, region $Region"

New-Item -ItemType Directory -Force (Join-Path $root ".bugtime") | Out-Null
$outputsFile = Join-Path $root ".bugtime\stack-outputs.json"

Write-Host "==> Installing Python dependencies" -ForegroundColor Cyan
Push-Location $root
try { uv sync --group dev --group infra; Check "uv sync" } finally { Pop-Location }

Push-Location (Join-Path $root "infra")
try {
    Write-Host "==> CDK bootstrap (one time per account/region, safe to re-run)" -ForegroundColor Cyan
    npx --yes aws-cdk@2 bootstrap "aws://$account/$Region"
    Check "cdk bootstrap"

    $cdkArgs = @("deploy", "BugtimeStack", "--require-approval", "never", "--outputs-file", $outputsFile)
    if ($AlertEmail) { $cdkArgs += @("-c", "alert_email=$AlertEmail") }
    if ($Prod) { $cdkArgs += @("-c", "dev_mode=false") }
    Write-Host "==> Deploying BugtimeStack (3-6 minutes the first time)" -ForegroundColor Cyan
    npx --yes aws-cdk@2 @cdkArgs
    Check "cdk deploy"
} finally { Pop-Location }

$outputs = (Get-Content $outputsFile -Raw | ConvertFrom-Json).BugtimeStack
Write-Host "    bucket: $($outputs.BucketName)"
Write-Host "    table:  $($outputs.TableName)"

if (-not $SkipSample) {
    Require sam "Install: winget install Amazon.SAM-CLI  (then open a new terminal)"
    Write-Host "==> Deploying sample app (stack 'bugtime-sample')" -ForegroundColor Cyan
    Push-Location $root
    try { uv run python scripts\vendor_sample.py; Check "vendor" } finally { Pop-Location }

    $version = "dev"
    if (Test-Path (Join-Path $root ".git")) { $version = "git:" + (git -C $root rev-parse --short HEAD) }

    Push-Location (Join-Path $root "examples\sample-app")
    try {
        sam build
        Check "sam build"
        sam deploy --stack-name bugtime-sample --resolve-s3 --capabilities CAPABILITY_IAM `
            --no-confirm-changeset --no-fail-on-empty-changeset --region $Region `
            --parameter-overrides `
              "BugtimeBucket=$($outputs.BucketName)" `
              "BugtimeKmsKeyArn=$($outputs.KmsKeyArn)" `
              "BugtimeSaltSecretArn=$($outputs.SaltSecretArn)" `
              "BugtimeCapturePolicyArn=$($outputs.CapturePolicyArn)" `
              "AppVersion=$version"
        Check "sam deploy"
    } finally { Pop-Location }

    Push-Location $root
    try {
        uv run bugtime --project-dir examples\sample-app --profile $AwsProfile --region $Region init --stack BugtimeStack
        Check "bugtime init"
    } finally { Pop-Location }
}

Write-Host ""
Write-Host "Done." -ForegroundColor Green
if ($AlertEmail) { Write-Host "  * Confirm the subscription email AWS just sent to $AlertEmail." }
if (-not $SkipSample) {
    Write-Host "  * Trigger the planted bugs:   .\scripts\trigger-bugs.ps1 -AwsProfile $AwsProfile -Region $Region"
    Write-Host "  * Then:  cd examples\sample-app ; uv run bugtime list ; uv run bugtime replay <SNAPSHOT_ID>"
}
