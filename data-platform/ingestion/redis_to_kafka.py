"""Redis Streams (events:mobile:raw) -> Redpanda/Kafka bridge with DLQ & event_id dedup."""

from __future__ import annotations

import argparse
import json
import logging
import time
from typing import Any, Protocol

from pydantic import ValidationError
from redis import Redis
from redis.exceptions import ResponseError

from ingestion.config import get_ingestion_settings
from ingestion.dedup_store import DedupStore, SqlDedupStore
from ingestion.schemas import DlqEnvelope, parse_stream_payload

logger = logging.getLogger(__name__)


class EventPublisher(Protocol):
    def publish(self, topic: str, key: str, value: dict[str, Any]) -> None: ...


class KafkaEventPublisher:
    """Synchronous Kafka/Redpanda publisher (acks=all) used before Redis XACK."""

    def __init__(self, bootstrap_servers: str) -> None:
        from kafka import KafkaProducer  # lazy import so tests don't require kafka-python-ng

        self._producer = KafkaProducer(
            bootstrap_servers=[s.strip() for s in bootstrap_servers.split(",") if s.strip()],
            acks="all",
            retries=3,
            key_serializer=lambda k: k.encode("utf-8"),
            value_serializer=lambda v: json.dumps(v, ensure_ascii=False).encode("utf-8"),
        )

    def publish(self, topic: str, key: str, value: dict[str, Any]) -> None:
        future = self._producer.send(topic, key=key, value=value)
        future.get(timeout=10)

    def close(self) -> None:
        self._producer.flush(timeout=5)
        self._producer.close()


class RedisToKafkaBridge:
    def __init__(
        self,
        redis_client: Any,
        publisher: EventPublisher,
        dedup_store: DedupStore,
        stream_key: str = "events:mobile:raw",
        consumer_group: str = "cg_redpanda_bridge",
        consumer_name: str = "bridge-1",
        events_topic: str = "mobile.touch.events",
        dlq_topic: str = "mobile.touch.dlq",
    ) -> None:
        self.redis = redis_client
        self.publisher = publisher
        self.dedup_store = dedup_store
        self.stream_key = stream_key
        self.consumer_group = consumer_group
        self.consumer_name = consumer_name
        self.events_topic = events_topic
        self.dlq_topic = dlq_topic

    def ensure_group(self) -> None:
        try:
            self.redis.xgroup_create(self.stream_key, self.consumer_group, id="0", mkstream=True)
        except ResponseError as exc:
            if "BUSYGROUP" not in str(exc):
                raise

    @staticmethod
    def _decode_msg_id(msg_id: Any) -> str:
        return msg_id.decode("utf-8") if isinstance(msg_id, bytes) else str(msg_id)

    @staticmethod
    def _serialize_raw_fields(fields: dict[Any, Any]) -> str:
        decoded = {
            (k.decode("utf-8") if isinstance(k, bytes) else str(k)): (
                v.decode("utf-8") if isinstance(v, bytes) else v
            )
            for k, v in fields.items()
        }
        return json.dumps(decoded, ensure_ascii=False, default=str)

    def process_batch(self, count: int = 100, block_ms: int = 1000) -> dict[str, int]:
        stats = {"read": 0, "forwarded": 0, "deduplicated": 0, "dlq": 0, "failed": 0}
        response = self.redis.xreadgroup(
            groupname=self.consumer_group,
            consumername=self.consumer_name,
            streams={self.stream_key: ">"},
            count=count,
            block=block_ms,
        )
        if not response:
            return stats

        for _stream, messages in response:
            for raw_msg_id, fields in messages:
                stats["read"] += 1
                msg_id = self._decode_msg_id(raw_msg_id)

                try:
                    event = parse_stream_payload(fields)
                except (ValueError, ValidationError, TypeError) as exc:
                    dlq = DlqEnvelope(
                        redis_msg_id=msg_id,
                        raw_payload=self._serialize_raw_fields(fields),
                        error_reason=str(exc),
                    )
                    try:
                        self.publisher.publish(
                            topic=self.dlq_topic,
                            key=msg_id,
                            value=dlq.model_dump(),
                        )
                        self.redis.xack(self.stream_key, self.consumer_group, raw_msg_id)
                        stats["dlq"] += 1
                    except Exception:
                        logger.exception("Failed to publish invalid message %s to DLQ; leaving pending", msg_id)
                        stats["failed"] += 1
                    continue

                claimed = self.dedup_store.claim_event(
                    event_id=event.event_id,
                    household_id=event.household_id,
                    redis_msg_id=msg_id,
                )
                if not claimed:
                    self.redis.xack(self.stream_key, self.consumer_group, raw_msg_id)
                    stats["deduplicated"] += 1
                    continue

                try:
                    self.publisher.publish(
                        topic=self.events_topic,
                        key=event.household_id,
                        value=event.model_dump(),
                    )
                except Exception:
                    logger.exception("Failed to publish event %s; releasing claim for retry", event.event_id)
                    self.dedup_store.release_event(event.event_id)
                    stats["failed"] += 1
                    continue

                self.redis.xack(self.stream_key, self.consumer_group, raw_msg_id)
                stats["forwarded"] += 1

        return stats


def main() -> None:
    parser = argparse.ArgumentParser(description="Bridge Redis Streams events to Redpanda/Kafka.")
    parser.add_argument("--once", action="store_true", help="Process a single batch and exit.")
    parser.add_argument("--batch-size", type=int, default=100)
    parser.add_argument("--block-ms", type=int, default=1000)
    parser.add_argument("--poll-interval", type=float, default=1.0)
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    settings = get_ingestion_settings()

    redis_client = Redis.from_url(
        settings.source_redis_url,
        decode_responses=True,
        socket_connect_timeout=settings.redis_socket_timeout,
        socket_timeout=settings.redis_socket_timeout,
        health_check_interval=30,
    )
    publisher = KafkaEventPublisher(settings.kafka_bootstrap_servers)
    dedup_store = SqlDedupStore(database_url=settings.dwh_database_url)
    bridge = RedisToKafkaBridge(
        redis_client=redis_client,
        publisher=publisher,
        dedup_store=dedup_store,
        stream_key=settings.redis_stream_key,
        consumer_group=settings.redis_consumer_group,
        consumer_name=settings.redis_consumer_name,
        events_topic=settings.kafka_events_topic,
        dlq_topic=settings.kafka_dlq_topic,
    )
    bridge.ensure_group()

    try:
        while True:
            stats = bridge.process_batch(count=args.batch_size, block_ms=args.block_ms)
            if stats["read"] > 0 or args.once:
                logger.info("bridge_batch_stats=%s", stats)
            if args.once:
                break
            if stats["read"] == 0:
                time.sleep(args.poll_interval)
    finally:
        publisher.close()


if __name__ == "__main__":
    main()
