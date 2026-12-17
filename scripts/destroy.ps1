<#
.SYNOPSIS  Delete the sample app and the BugtimeStack (all snapshots and index data) from AWS.
#>
param(
    [string]$AwsProfile = "bugtime",
    [string]$Region = "ap-south-1"
)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot

Write-Host "This permanently deletes the 'bugtime-sample' and 'BugtimeStack' stacks in $Region," -ForegroundColor Yellow
Write-Host "including every stored snapshot and the DynamoDB index (dev mode). It cannot be undone." -ForegroundColor Yellow
$answer = Read-Host "Type DELETE to continue"
if ($answer -ne "DELETE") { Write-Host "Cancelled."; exit 1 }

$env:AWS_PROFILE = $AwsProfile
$env:AWS_REGION = $Region
$env:CDK_DEFAULT_REGION = $Region

if (Get-Command sam -ErrorAction SilentlyContinue) {
    sam delete --stack-name bugtime-sample --region $Region --no-prompts
}
Push-Location (Join-Path $root "infra")
try { npx --yes aws-cdk@2 destroy BugtimeStack --force } finally { Pop-Location }
