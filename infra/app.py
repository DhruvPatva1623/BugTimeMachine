#!/usr/bin/env python3
"""CDK entry point. Deploy with:  npx aws-cdk@2 deploy BugtimeStack  (from this folder).

Context flags (-c key=value):
  alert_email=you@example.com   subscribe an email to crash alerts (confirm the email AWS sends)
  dev_mode=true                 bucket/table are deleted with the stack (default). Use false for prod.
"""

import os

import aws_cdk as cdk

from bugtime_stack import BugtimeStack

app = cdk.App()
BugtimeStack(
    app,
    "BugtimeStack",
    alert_email=app.node.try_get_context("alert_email") or None,
    dev_mode=str(app.node.try_get_context("dev_mode")).lower() != "false",
    env=cdk.Environment(
        account=os.environ.get("CDK_DEFAULT_ACCOUNT"),
        region=os.environ.get("CDK_DEFAULT_REGION", "ap-south-1"),
    ),
)
app.synth()
