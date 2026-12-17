import os

import pytest

# Fake credentials so nothing can ever reach a real AWS account from tests.
os.environ.setdefault("AWS_ACCESS_KEY_ID", "testing")
os.environ.setdefault("AWS_SECRET_ACCESS_KEY", "testing")
os.environ.setdefault("AWS_SESSION_TOKEN", "testing")
os.environ["AWS_DEFAULT_REGION"] = "ap-south-1"
os.environ["AWS_REGION"] = "ap-south-1"

BUCKET = "bugtime-snapshots-test"
TABLE = "bugtime-test"


@pytest.fixture
def aws():
    """moto-backed S3 bucket, DynamoDB table (same schema as the stack) and SNS topic."""
    boto3 = pytest.importorskip("boto3")
    moto = pytest.importorskip("moto")
    from bugtime.core.keys import TABLE_DEFINITION
    from bugtime.indexer import handler as indexer

    with moto.mock_aws():
        indexer.reset_clients()
        s3 = boto3.client("s3")
        s3.create_bucket(Bucket=BUCKET, CreateBucketConfiguration={"LocationConstraint": "ap-south-1"})
        ddb = boto3.client("dynamodb")
        ddb.create_table(TableName=TABLE, **TABLE_DEFINITION)
        topic = boto3.client("sns").create_topic(Name="bugtime-alerts")["TopicArn"]
        os.environ["BUGTIME_TABLE"] = TABLE
        os.environ["BUGTIME_TOPIC_ARN"] = topic
        yield {"s3": s3, "ddb": ddb, "table": boto3.resource("dynamodb").Table(TABLE), "topic": topic}
        indexer.reset_clients()


def apigw_v2_event(body: str, *, route: str = "POST /orders", path: str = "/orders",
                   headers: dict | None = None, query: str = "", path_params: dict | None = None) -> dict:
    method, _, _ = route.partition(" ")
    event = {
        "version": "2.0",
        "routeKey": route,
        "rawPath": path,
        "rawQueryString": query,
        "cookies": ["session=abc123secret"],
        "headers": {
            "content-type": "application/json",
            "authorization": "Bearer eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0In0.c2lnbmF0dXJl",
            "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/131.0",
            "x-forwarded-for": "49.36.120.17, 10.0.0.1",
            "host": "abc123.execute-api.ap-south-1.amazonaws.com",
            **(headers or {}),
        },
        "requestContext": {
            "accountId": "123456789012",
            "apiId": "abc123",
            "domainName": "abc123.execute-api.ap-south-1.amazonaws.com",
            "requestId": "Kq1x-req-1",
            "routeKey": route,
            "stage": "$default",
            "time": "17/Dec/2026:08:41:22 +0000",
            "timeEpoch": 1797497282000,
            "http": {"method": method, "path": path, "protocol": "HTTP/1.1",
                     "sourceIp": "49.36.120.17", "userAgent": "Mozilla/5.0 (Windows NT 10.0)"},
            "authorizer": {"jwt": {"claims": {"email": "priya.sharma@gmail.com", "sub": "user-123"}}},
        },
        "body": body,
        "isBase64Encoded": False,
    }
    if query:
        from urllib.parse import parse_qsl

        event["queryStringParameters"] = dict(parse_qsl(query))
    if path_params:
        event["pathParameters"] = path_params
    return event


class FakeContext:
    function_name = "sample-app-OrdersFunction-AbC123"
    function_version = "$LATEST"
    memory_limit_in_mb = 256

    def __init__(self, remaining_ms: int = 10_000):
        self._remaining = remaining_ms

    def get_remaining_time_in_millis(self):
        return self._remaining
