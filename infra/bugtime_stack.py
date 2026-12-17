"""All AWS resources for Bug Time Machine, in one stack.

  KMS key ──encrypts──> S3 bucket (snapshots/, quarantine/, invalid/) + DynamoDB table
  S3 ObjectCreated(snapshots/) ──> SQS queue (+DLQ) ──> Indexer Lambda ──> DynamoDB, SNS
  Managed policies:  BugtimeCapture (attach to your app's Lambda role)
                     BugtimeDeveloper (attach to developers / Identity Center permission set)
  Alarms -> SNS: DLQ not empty, indexer errors, PII quarantined, capture-library errors.
"""

from __future__ import annotations

from pathlib import Path

from aws_cdk import (
    CfnOutput,
    Duration,
    RemovalPolicy,
    Stack,
    aws_cloudwatch as cw,
    aws_cloudwatch_actions as cw_actions,
    aws_dynamodb as ddb,
    aws_iam as iam,
    aws_kms as kms,
    aws_lambda as lambda_,
    aws_lambda_event_sources as event_sources,
    aws_logs as logs,
    aws_s3 as s3,
    aws_s3_notifications as s3n,
    aws_secretsmanager as secretsmanager,
    aws_sns as sns,
    aws_sns_subscriptions as subs,
    aws_sqs as sqs,
)
from constructs import Construct

SRC_DIR = Path(__file__).resolve().parents[1] / "src"
RETENTION_DAYS = (1, 3, 7, 14, 30)  # must match bugtime.core.config.ALLOWED_RETENTION_DAYS


class BugtimeStack(Stack):
    def __init__(self, scope: Construct, construct_id: str, *, alert_email: str | None = None,
                 dev_mode: bool = True, **kwargs) -> None:
        super().__init__(scope, construct_id, **kwargs)
        removal = RemovalPolicy.DESTROY if dev_mode else RemovalPolicy.RETAIN

        # ---------------------------------------------------------------- KMS
        key = kms.Key(
            self, "Key",
            alias="alias/bugtime",
            description="Encrypts Bug Time Machine snapshots and index",
            enable_key_rotation=True,
            removal_policy=removal,
        )

        # ----------------------------------------------------------------- S3
        lifecycle = [
            s3.LifecycleRule(
                id=f"snapshots-{d}d",
                prefix="snapshots/",
                tag_filters={"retention": f"{d}d"},
                expiration=Duration.days(d),
            )
            for d in RETENTION_DAYS
        ] + [
            s3.LifecycleRule(id="quarantine-1d", prefix="quarantine/", expiration=Duration.days(1)),
            s3.LifecycleRule(id="invalid-1d", prefix="invalid/", expiration=Duration.days(1)),
            s3.LifecycleRule(id="abort-multipart", abort_incomplete_multipart_upload_after=Duration.days(1)),
        ]
        bucket = s3.Bucket(
            self, "Snapshots",
            encryption=s3.BucketEncryption.KMS,
            encryption_key=key,
            bucket_key_enabled=True,
            block_public_access=s3.BlockPublicAccess.BLOCK_ALL,
            object_ownership=s3.ObjectOwnership.BUCKET_OWNER_ENFORCED,
            enforce_ssl=True,
            versioned=False,  # versions would keep "deleted" snapshots past retention
            lifecycle_rules=lifecycle,
            removal_policy=removal,
            auto_delete_objects=dev_mode,
        )

        # ----------------------------------------------------------- DynamoDB
        table = ddb.Table(
            self, "Index",
            partition_key=ddb.Attribute(name="PK", type=ddb.AttributeType.STRING),
            sort_key=ddb.Attribute(name="SK", type=ddb.AttributeType.STRING),
            billing_mode=ddb.BillingMode.PAY_PER_REQUEST,
            encryption=ddb.TableEncryption.CUSTOMER_MANAGED,
            encryption_key=key,
            time_to_live_attribute="expires_at",
            # The index holds no personal data, so backups don't extend PII retention.
            point_in_time_recovery_specification=ddb.PointInTimeRecoverySpecification(
                point_in_time_recovery_enabled=True),
            removal_policy=removal,
        )
        for i in (1, 2, 3):
            table.add_global_secondary_index(
                index_name=f"GSI{i}",
                partition_key=ddb.Attribute(name=f"GSI{i}PK", type=ddb.AttributeType.STRING),
                sort_key=ddb.Attribute(name=f"GSI{i}SK", type=ddb.AttributeType.STRING),
                projection_type=ddb.ProjectionType.ALL,
            )

        # --------------------------------------------------------- SQS + SNS
        dlq = sqs.Queue(self, "IndexDlq", retention_period=Duration.days(14),
                        encryption=sqs.QueueEncryption.SQS_MANAGED, enforce_ssl=True)
        queue = sqs.Queue(
            self, "IndexQueue",
            visibility_timeout=Duration.seconds(180),  # >= 3 x indexer timeout
            encryption=sqs.QueueEncryption.SQS_MANAGED,
            enforce_ssl=True,
            dead_letter_queue=sqs.DeadLetterQueue(max_receive_count=3, queue=dlq),
        )
        bucket.add_event_notification(
            s3.EventType.OBJECT_CREATED,
            s3n.SqsDestination(queue),
            s3.NotificationKeyFilter(prefix="snapshots/"),
        )

        topic = sns.Topic(self, "Alerts", display_name="Bug Time Machine alerts")
        if alert_email:
            topic.add_subscription(subs.EmailSubscription(alert_email))

        # Salt for consistent fakes. Readable by app roles only (never by developers).
        salt = secretsmanager.Secret(
            self, "RedactionSalt",
            description="HMAC salt for Bug Time Machine shape-preserving fakes",
            generate_secret_string=secretsmanager.SecretStringGenerator(
                password_length=48, exclude_punctuation=True),
            removal_policy=removal,
        )

        # ------------------------------------------------------------ Indexer
        indexer_logs = logs.LogGroup(self, "IndexerLogs", retention=logs.RetentionDays.ONE_WEEK,
                                     removal_policy=removal)
        indexer = lambda_.Function(
            self, "Indexer",
            runtime=lambda_.Runtime.PYTHON_3_13,
            architecture=lambda_.Architecture.ARM_64,
            handler="bugtime.indexer.handler.handler",
            code=lambda_.Code.from_asset(
                str(SRC_DIR),
                exclude=["bugtime/cli/**", "**/__pycache__/**", "*.egg-info/**"],
            ),
            memory_size=512,
            timeout=Duration.seconds(60),
            environment={"BUGTIME_TABLE": table.table_name, "BUGTIME_TOPIC_ARN": topic.topic_arn},
            log_group=indexer_logs,
            description="Validates, re-scans and indexes Bug Time Machine snapshots",
        )
        indexer.add_event_source(event_sources.SqsEventSource(
            queue, batch_size=10, report_batch_item_failures=True))
        bucket.grant_read_write(indexer)
        bucket.grant_delete(indexer)
        table.grant_read_write_data(indexer)
        topic.grant_publish(indexer)

        # ---------------------------------------------------- Managed policies
        capture_policy = iam.ManagedPolicy(
            self, "CapturePolicy",
            description="Attach to application Lambda roles: write-only access to snapshots",
            statements=[
                iam.PolicyStatement(actions=["s3:PutObject", "s3:PutObjectTagging"],
                                    resources=[bucket.arn_for_objects("snapshots/*")]),
                iam.PolicyStatement(actions=["kms:GenerateDataKey", "kms:Encrypt"],
                                    resources=[key.key_arn]),
                iam.PolicyStatement(actions=["secretsmanager:GetSecretValue"],
                                    resources=[salt.secret_arn]),
            ],
        )
        developer_policy = iam.ManagedPolicy(
            self, "DeveloperPolicy",
            managed_policy_name=f"BugtimeDeveloper-{self.region}",
            description="Attach to developers: list, read and replay snapshots",
            statements=[
                iam.PolicyStatement(
                    actions=["dynamodb:GetItem", "dynamodb:Query", "dynamodb:PutItem", "dynamodb:UpdateItem"],
                    resources=[table.table_arn, f"{table.table_arn}/index/*"]),
                iam.PolicyStatement(actions=["s3:GetObject"],
                                    resources=[bucket.arn_for_objects("snapshots/*")]),
                iam.PolicyStatement(actions=["kms:Decrypt"], resources=[key.key_arn]),
                iam.PolicyStatement(actions=["cloudformation:DescribeStacks"], resources=[self.stack_id]),
            ],
        )

        # -------------------------------------------------------------- Alarms
        action = cw_actions.SnsAction(topic)

        def alarm(name: str, metric: cw.IMetric, description: str) -> None:
            a = cw.Alarm(
                self, name, metric=metric, threshold=0, evaluation_periods=1,
                comparison_operator=cw.ComparisonOperator.GREATER_THAN_THRESHOLD,
                treat_missing_data=cw.TreatMissingData.NOT_BREACHING,
                alarm_description=description,
            )
            a.add_alarm_action(action)

        five_min = Duration.minutes(5)
        alarm("DlqAlarm", dlq.metric_approximate_number_of_messages_visible(period=five_min),
              "Snapshots failed indexing 3 times (see indexer logs)")
        alarm("IndexerErrorsAlarm", indexer.metric_errors(period=five_min), "Indexer Lambda errors")
        alarm("PiiQuarantinedAlarm",
              cw.Metric(namespace="Bugtime", metric_name="PiiQuarantined", statistic="Sum", period=five_min),
              "A snapshot still contained personal data and was quarantined. Review redaction rules.")
        alarm("CaptureErrorsAlarm",
              cw.Metric(namespace="Bugtime", metric_name="CaptureInternalError", statistic="Sum", period=five_min),
              "The capture library hit an internal error (the app kept working)")

        # ------------------------------------------------------------- Outputs
        outputs = {
            "BucketName": bucket.bucket_name,
            "TableName": table.table_name,
            "KmsKeyArn": key.key_arn,
            "TopicArn": topic.topic_arn,
            "SaltSecretArn": salt.secret_arn,
            "CapturePolicyArn": capture_policy.managed_policy_arn,
            "DeveloperPolicyArn": developer_policy.managed_policy_arn,
            "Region": self.region,
        }
        for name, value in outputs.items():
            CfnOutput(self, name, value=value)
