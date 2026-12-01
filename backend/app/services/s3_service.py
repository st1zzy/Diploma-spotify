import boto3
from botocore.config import Config as BotoConfig
from app.core.config import get_settings

settings = get_settings()


class S3Service:
    def __init__(self):
        self.client = boto3.client(
            "s3",
            endpoint_url=settings.S3_ENDPOINT,
            aws_access_key_id=settings.S3_ACCESS_KEY,
            aws_secret_access_key=settings.S3_SECRET_KEY,
            region_name=settings.S3_REGION,
            config=BotoConfig(signature_version="s3v4"),
        )
        self.bucket = settings.S3_BUCKET_NAME
        self._ensure_bucket()

    def _ensure_bucket(self):
        try:
            self.client.head_bucket(Bucket=self.bucket)
        except Exception:
            self.client.create_bucket(Bucket=self.bucket)

    async def upload_file(self, key: str, data: bytes, content_type: str = "audio/mpeg"):
        self.client.put_object(
            Bucket=self.bucket,
            Key=key,
            Body=data,
            ContentType=content_type,
        )

    def get_file(self, key: str) -> dict:
        return self.client.get_object(Bucket=self.bucket, Key=key)

    def get_file_stream(self, key: str, range_header: str = None) -> dict:
        kwargs = {"Bucket": self.bucket, "Key": key}
        if range_header:
            kwargs["Range"] = range_header
        return self.client.get_object(**kwargs)

    def get_file_size(self, key: str) -> int:
        response = self.client.head_object(Bucket=self.bucket, Key=key)
        return response["ContentLength"]

    def generate_presigned_url(self, key: str, expires_in: int = 3600) -> str:
        return self.client.generate_presigned_url(
            "get_object",
            Params={"Bucket": self.bucket, "Key": key},
            ExpiresIn=expires_in,
        )

    async def delete_file(self, key: str):
        self.client.delete_object(Bucket=self.bucket, Key=key)
