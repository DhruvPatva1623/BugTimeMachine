"""S3 upload with tight timeouts. Only ever called on the failure path."""

from __future__ import annotations

from urllib.parse import urlencode


class S3Uploader:
    def __init__(self, bucket: str, kms_key_id: str | None = None, client=None):
        self.bucket = bucket
        self.kms_key_id = kms_key_id
        self._client = client

    def _get_client(self):
        if self._client is None:
            import boto3  # present in the Lambda runtime; imported lazily to keep cold start small
            from botocore.config import Config as BotoConfig

            self._client = boto3.client(
                "s3",
                config=BotoConfig(
                    connect_timeout=0.3,
                    read_timeout=1.0,
                    retries={"max_attempts": 2, "mode": "standard"},
                ),
            )
        return self._client

    def put(self, key: str, body: bytes, tags: dict[str, str]) -> None:
        kwargs = {
            "Bucket": self.bucket,
            "Key": key,
            "Body": body,
            "ContentType": "application/gzip",
            "Tagging": urlencode(tags),
        }
        if self.kms_key_id:
            kwargs["ServerSideEncryption"] = "aws:kms"
            kwargs["SSEKMSKeyId"] = self.kms_key_id
        self._get_client().put_object(**kwargs)
