"""Idempotent MinIO bucket initializer (replaces removed minio/mc Docker Hub image)."""

from __future__ import annotations

import logging
import sys
import time

import boto3
import httpx
from botocore.exceptions import ClientError

from ingestion.config import get_ingestion_settings

logger = logging.getLogger(__name__)
DEFAULT_BUCKETS = ("bronze", "silver", "gold")


def wait_for_minio(endpoint_url: str, max_attempts: int = 30, delay_sec: float = 1.0) -> None:
    health_url = f"{endpoint_url.rstrip('/')}/minio/health/live"
    for attempt in range(1, max_attempts + 1):
        try:
            resp = httpx.get(health_url, timeout=2.0)
            if resp.status_code == 200:
                logger.info("MinIO healthy at %s (attempt %d)", health_url, attempt)
                return
        except Exception:
            pass
        time.sleep(delay_sec)
    raise RuntimeError(f"MinIO did not become healthy at {health_url} after {max_attempts} attempts.")


def ensure_buckets(
    endpoint_url: str,
    access_key: str,
    secret_key: str,
    buckets: tuple[str, ...] = DEFAULT_BUCKETS,
) -> None:
    s3 = boto3.client(
        "s3",
        endpoint_url=endpoint_url,
        aws_access_key_id=access_key,
        aws_secret_access_key=secret_key,
        region_name="us-east-1",
    )
    for bucket in buckets:
        try:
            s3.create_bucket(Bucket=bucket)
            logger.info("Created bucket: %s", bucket)
        except ClientError as exc:
            code = exc.response.get("Error", {}).get("Code", "")
            if code in {"BucketAlreadyOwnedByYou", "BucketAlreadyExists"}:
                logger.info("Bucket already exists: %s", bucket)
            else:
                raise


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    settings = get_ingestion_settings()
    wait_for_minio(settings.minio_endpoint)
    ensure_buckets(
        endpoint_url=settings.minio_endpoint,
        access_key=settings.minio_access_key,
        secret_key=settings.minio_secret_key,
    )
    print("Buckets ready:", ", ".join(DEFAULT_BUCKETS))


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        logger.error("Bucket initialization failed: %s", exc)
        sys.exit(1)
