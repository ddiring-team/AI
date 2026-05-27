"""S3 클라이언트 + 비동기 업로드 + presigned URL 발급.

IAM User access key 방식으로 인증. presigned URL 만료는 최대 7일 (AWS 한도).
boto3는 sync only — `asyncio.to_thread`로 thread pool에 위임하여 async 호출 가능.
"""
import asyncio
from functools import lru_cache

import boto3

from app.core.config import get_settings


@lru_cache
def _client():
    s = get_settings()
    return boto3.client(
        "s3",
        aws_access_key_id=s.aws_s3_access_key_id,
        aws_secret_access_key=s.aws_s3_secret_access_key,
        region_name=s.aws_s3_region,
    )


async def upload_audio(key: str, audio: bytes) -> None:
    """오디오 바이너리를 S3에 비동기 업로드."""
    bucket = get_settings().aws_s3_bucket
    await asyncio.to_thread(
        _client().put_object,
        Bucket=bucket,
        Key=key,
        Body=audio,
        ContentType="audio/mpeg",
    )


def generate_presigned_url(key: str) -> str:
    """GetObject용 presigned URL 발급 (로컬 서명, 네트워크 호출 없음)."""
    s = get_settings()
    return _client().generate_presigned_url(
        "get_object",
        Params={"Bucket": s.aws_s3_bucket, "Key": key},
        ExpiresIn=s.tts_presigned_expires_sec,
    )
