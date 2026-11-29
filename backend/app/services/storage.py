"""Image storage: S3-compatible (AWS S3, Cloudflare R2, MinIO) or local disk for dev.

Public images get a public URL. Private files (ID/PAN documents) never do;
they are shown to admins through short-lived signed URLs.
"""

import asyncio
from pathlib import Path

from app.config import get_settings


class LocalStorage:
    def __init__(self, root: str):
        self.root = Path(root)

    async def put(self, key: str, data: bytes, content_type: str, public: bool) -> str:
        path = self.root / key
        path.parent.mkdir(parents=True, exist_ok=True)
        await asyncio.to_thread(path.write_bytes, data)
        base = get_settings().api_public_url.rstrip("/")
        return f"{base}/uploads/{key}" if public else key

    def private_url(self, key: str) -> str:
        return f"local-private://{key}"  # dev only; there is no public route for private files


class S3Storage:
    def __init__(self):
        import boto3

        s = get_settings()
        self.bucket = s.s3_bucket
        self.public_base = s.s3_public_base_url.rstrip("/")
        self.client = boto3.client(
            "s3",
            region_name=s.s3_region,
            endpoint_url=s.s3_endpoint_url or None,
            aws_access_key_id=s.s3_access_key_id,
            aws_secret_access_key=s.s3_secret_access_key,
        )

    async def put(self, key: str, data: bytes, content_type: str, public: bool) -> str:
        await asyncio.to_thread(
            self.client.put_object,
            Bucket=self.bucket,
            Key=key,
            Body=data,
            ContentType=content_type,
            CacheControl="public, max-age=31536000, immutable" if public else "private, no-store",
        )
        return f"{self.public_base}/{key}" if public else key

    def private_url(self, key: str) -> str:
        return self.client.generate_presigned_url(
            "get_object", Params={"Bucket": self.bucket, "Key": key}, ExpiresIn=600
        )


_storage = None


def get_storage():
    global _storage
    if _storage is None:
        _storage = S3Storage() if get_settings().storage_backend == "s3" else LocalStorage(get_settings().local_upload_dir)
    return _storage


def set_storage(storage) -> None:
    global _storage
    _storage = storage
