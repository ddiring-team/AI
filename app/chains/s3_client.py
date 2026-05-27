"""S3 클라이언트 + 비동기 업로드 + public URL 빌더.

업로드 인증은 IAM User access key 방식. 객체 GET은 버킷 public 정책에 의존
(`Principal: "*", Action: s3:GetObject`) — 서명 없는 직접 URL로 재생 가능.
boto3는 sync only — `asyncio.to_thread`로 thread pool에 위임하여 async 호출.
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


def public_url(key: str) -> str:
    """버킷 public 정책에 의존하는 서명 없는 직접 URL."""
    s = get_settings()
    return f"https://{s.aws_s3_bucket}.s3.{s.aws_s3_region}.amazonaws.com/{key}"
