<#
.SYNOPSIS  Call the sample app's three buggy endpoints so snapshots get captured.
.EXAMPLE   .\scripts\trigger-bugs.ps1 -AwsProfile bugtime -Region ap-south-1
#>
param(
    [string]$AwsProfile = "bugtime",
    [string]$Region = "ap-south-1"
)
$ErrorActionPreference = "Stop"

$api = aws cloudformation describe-stacks --stack-name bugtime-sample --profile $AwsProfile --region $Region `
    --query "Stacks[0].Outputs[?OutputKey=='ApiUrl'].OutputValue" --output text
if ($LASTEXITCODE -ne 0 -or -not $api) { throw "Sample stack not found. Run scripts\deploy.ps1 first." }
Write-Host "API: $api"

function Call([string]$method, [string]$path, [string]$body) {
    try {
        if ($body) {
            Invoke-RestMethod -Method $method -Uri "$api$path" -ContentType "application/json" -Body $body | Out-Null
        } else {
            Invoke-RestMethod -Method $method -Uri "$api$path" | Out-Null
        }
        Write-Host "  $method $path -> ok (no bug?)"
    } catch {
        Write-Host "  $method $path -> $($_.Exception.Response.StatusCode.value__) (expected: the bug fired)"
    }
}

Call "POST" "/orders" '{"customer":{"name":"Priya Sharma","email":"priya.sharma@gmail.com"},"items":[{"sku":"SKU-1","price":499,"qty":2}],"pickup":true}'
Call "POST" "/users" '{"name":"Rahul Verma","email":"rahul@example.org","phone":"+91 98765 43210"}'
Call "GET" "/discount?qty=0" ""

Write-Host ""
Write-Host "Snapshots are indexed within ~10 seconds. Next:"
Write-Host "  cd examples\sample-app"
Write-Host "  uv run bugtime list"
Write-Host "  uv run bugtime replay <SNAPSHOT_ID>"
