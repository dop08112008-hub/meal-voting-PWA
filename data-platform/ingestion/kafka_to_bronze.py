"""Redpanda/Kafka -> MinIO Bronze Parquet writer + idempotent DWH staging upsert."""

from __future__ import annotations

import argparse
import io
import json
import logging
import time
import uuid
from collections import defaultdict
from typing import Any, Protocol

from pydantic import ValidationError

from ingestion.config import get_ingestion_settings
from ingestion.dedup_store import StagingEventRepository
from ingestion.schemas import MobileEventV1

logger = logging.getLogger(__name__)


class ObjectWriter(Protocol):
    def put_bytes(self, key: str, data: bytes, content_type: str = "application/octet-stream") -> None: ...


class MinioObjectWriter:
    """S3-compatible object writer targeting MinIO Bronze bucket."""

    def __init__(self, endpoint_url: str, access_key: str, secret_key: str, bucket: str) -> None:
        import boto3  # lazy import so tests run without boto3

        self.bucket = bucket
        self._client = boto3.client(
            "s3",
            endpoint_url=endpoint_url,
            aws_access_key_id=access_key,
            aws_secret_access_key=secret_key,
            region_name="us-east-1",
        )

    def put_bytes(self, key: str, data: bytes, content_type: str = "application/octet-stream") -> None:
        self._client.put_object(
            Bucket=self.bucket,
            Key=key,
            Body=data,
            ContentType=content_type,
        )


def build_bronze_key(event_date: str, household_id: str, batch_id: str) -> str:
    return f"mobile_events/dt={event_date}/household_id={household_id}/part-{batch_id}.parquet"


def group_events_by_partition(
    events: list[MobileEventV1],
) -> dict[tuple[str, str], list[MobileEventV1]]:
    """Strictly separate (dt, household_id) so family_main and sim_benchmark never mix."""
    partitions: dict[tuple[str, str], list[MobileEventV1]] = defaultdict(list)
    for ev in events:
        partitions[(ev.event_date_vn(), ev.household_id)].append(ev)
    return dict(partitions)


def events_to_parquet_bytes(events: list[MobileEventV1]) -> bytes:
    """Serialize validated MobileEventV1 records to Parquet bytes with JSON payload column."""
    import pyarrow as pa
    import pyarrow.parquet as pq

    rows = [
        {
            "event_id": ev.event_id,
            "household_id": ev.household_id,
            "member_id": ev.member_id,
            "session_id": ev.session_id,
            "meal_session_id": ev.meal_session_id,
            "event_type": ev.event_type,
            "device_os": ev.device_os,
            "model_variant": ev.model_variant,
            "schema_version": ev.schema_version,
            "client_ts": ev.client_ts,
            "event_date": ev.event_date_vn(),
            "payload_json": json.dumps(ev.payload, ensure_ascii=False),
        }
        for ev in events
    ]
    table = pa.Table.from_pylist(rows)
    buffer = io.BytesIO()
    pq.write_table(table, buffer, compression="snappy")
    return buffer.getvalue()


class BronzeBatchProcessor:
    def __init__(
        self,
        object_writer: ObjectWriter,
        staging_repo: StagingEventRepository,
        serializer=events_to_parquet_bytes,
    ) -> None:
        self.object_writer = object_writer
        self.staging_repo = staging_repo
        self.serializer = serializer

    def process_records(self, raw_records: list[dict[str, Any]], batch_id: str | None = None) -> dict[str, Any]:
        resolved_batch_id = batch_id or uuid.uuid4().hex[:12]
        valid_events: list[MobileEventV1] = []
        seen_ids: set[str] = set()
        invalid = 0
        batch_dedup = 0

        for raw in raw_records:
            try:
                ev = MobileEventV1.model_validate(raw)
            except (ValidationError, ValueError, TypeError):
                invalid += 1
                continue
            if ev.event_id in seen_ids:
                batch_dedup += 1
                continue
            seen_ids.add(ev.event_id)
            valid_events.append(ev)

        partitions = group_events_by_partition(valid_events)
        written_keys: list[str] = []
        for (event_date, household_id), part_events in sorted(partitions.items()):
            key = build_bronze_key(event_date, household_id, resolved_batch_id)
            parquet_bytes = self.serializer(part_events)
            self.object_writer.put_bytes(key, parquet_bytes, content_type="application/octet-stream")
            written_keys.append(key)

        staging_stats = self.staging_repo.upsert_events(valid_events)
        return {
            "received": len(raw_records),
            "valid": len(valid_events),
            "invalid": invalid,
            "batch_dedup": batch_dedup,
            "files_written": len(written_keys),
            "written_keys": written_keys,
            "staging_inserted": staging_stats["inserted"],
            "staging_skipped": staging_stats["skipped"],
        }


def main() -> None:
    parser = argparse.ArgumentParser(description="Consume Kafka events into MinIO Bronze Parquet + DWH staging.")
    parser.add_argument("--once", action="store_true", help="Consume one micro-batch and exit.")
    parser.add_argument("--batch-size", type=int, default=200)
    parser.add_argument("--batch-timeout-sec", type=float, default=5.0)
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    settings = get_ingestion_settings()

    from kafka import KafkaConsumer

    consumer = KafkaConsumer(
        settings.kafka_events_topic,
        bootstrap_servers=[s.strip() for s in settings.kafka_bootstrap_servers.split(",") if s.strip()],
        group_id=settings.kafka_consumer_group,
        enable_auto_commit=False,
        auto_offset_reset="earliest",
        value_deserializer=lambda b: json.loads(b.decode("utf-8")),
    )
    writer = MinioObjectWriter(
        endpoint_url=settings.minio_endpoint,
        access_key=settings.minio_access_key,
        secret_key=settings.minio_secret_key,
        bucket=settings.minio_bronze_bucket,
    )
    staging_repo = StagingEventRepository(database_url=settings.dwh_database_url)
    processor = BronzeBatchProcessor(object_writer=writer, staging_repo=staging_repo)

    try:
        while True:
            raw_batch: list[dict[str, Any]] = []
            deadline = time.monotonic() + args.batch_timeout_sec
            while len(raw_batch) < args.batch_size and time.monotonic() < deadline:
                polled = consumer.poll(timeout_ms=500, max_records=args.batch_size - len(raw_batch))
                for _tp, messages in polled.items():
                    for msg in messages:
                        if isinstance(msg.value, dict):
                            raw_batch.append(msg.value)
                if not polled and args.once and raw_batch:
                    break

            if raw_batch:
                stats = processor.process_records(raw_batch)
                # Commit Kafka offsets only after both MinIO upload and DWH upsert succeed.
                consumer.commit()
                logger.info("bronze_batch_stats=%s", stats)
            elif args.once:
                logger.info("bronze_batch_stats={'received': 0}")

            if args.once:
                break
    finally:
        consumer.close()


if __name__ == "__main__":
    main()
