import json
import sys
from pathlib import Path
from typing import Any

from sqlalchemy import create_engine

DATA_PLATFORM_ROOT = Path(__file__).resolve().parents[1]
if str(DATA_PLATFORM_ROOT) not in sys.path:
    sys.path.insert(0, str(DATA_PLATFORM_ROOT))

from ingestion.dedup_store import SqlDedupStore, StagingEventRepository  # noqa: E402
from ingestion.kafka_to_bronze import BronzeBatchProcessor  # noqa: E402
from ingestion.redis_to_kafka import RedisToKafkaBridge  # noqa: E402


class FakeRedis:
    def __init__(self, batches: list[list[tuple[str, dict[str, Any]]]]) -> None:
        self._batches = list(batches)
        self.acked: list[tuple[str, str, str]] = []
        self.groups_created: list[tuple[str, str]] = []

    def xgroup_create(self, stream_key: str, group: str, id: str = "0", mkstream: bool = True) -> None:
        self.groups_created.append((stream_key, group))

    def xreadgroup(self, groupname: str, consumername: str, streams: dict[str, str], count: int = 100, block: int = 1000):
        if not self._batches:
            return []
        batch = self._batches.pop(0)
        if not batch:
            return []
        stream_key = next(iter(streams.keys()))
        return [(stream_key, batch)]

    def xack(self, stream_key: str, group: str, msg_id: str) -> int:
        self.acked.append((stream_key, group, msg_id))
        return 1


class FakePublisher:
    def __init__(self, fail_once_for_topic: str | None = None) -> None:
        self.published: list[tuple[str, str, dict[str, Any]]] = []
        self._fail_once_for_topic = fail_once_for_topic

    def publish(self, topic: str, key: str, value: dict[str, Any]) -> None:
        if self._fail_once_for_topic == topic:
            self._fail_once_for_topic = None
            raise RuntimeError("Transient Kafka broker error")
        self.published.append((topic, key, value))


class FakeObjectWriter:
    def __init__(self) -> None:
        self.objects: dict[str, bytes] = {}

    def put_bytes(self, key: str, data: bytes, content_type: str = "application/octet-stream") -> None:
        self.objects[key] = data


def _make_event(event_id: str, household_id: str = "family_main", event_type: str = "vote_cast") -> dict[str, Any]:
    return {
        "event_id": event_id,
        "household_id": household_id,
        "member_id": "member_anh",
        "session_id": "sess-001",
        "meal_session_id": "meal-2026-12-31-dinner",
        "event_type": event_type,
        "device_os": "ios",
        "model_variant": "champion_v1",
        "schema_version": "1.0",
        "client_ts": "2026-12-31T15:35:00+07:00",
        "payload": {"menu_id": "combo_1"},
    }


def _sqlite_engine(tmp_path: Path, name: str):
    return create_engine(f"sqlite:///{(tmp_path / name).as_posix()}", future=True)


def test_valid_event_forwarded_claimed_and_acked(tmp_path: Path):
    ev = _make_event("ev-valid-001")
    redis = FakeRedis([[("1-0", {"payload": json.dumps(ev)})]])
    publisher = FakePublisher()
    dedup = SqlDedupStore(engine=_sqlite_engine(tmp_path, "dedup1.db"))
    bridge = RedisToKafkaBridge(redis_client=redis, publisher=publisher, dedup_store=dedup)

    bridge.ensure_group()
    stats = bridge.process_batch()

    assert stats == {"read": 1, "forwarded": 1, "deduplicated": 0, "dlq": 0, "failed": 0}
    assert len(publisher.published) == 1
    topic, key, body = publisher.published[0]
    assert topic == "mobile.touch.events"
    assert key == "family_main"
    assert body["event_id"] == "ev-valid-001"
    assert redis.acked == [("events:mobile:raw", "cg_redpanda_bridge", "1-0")]


def test_invalid_messages_routed_to_dlq_and_acked(tmp_path: Path):
    bad_event_type = _make_event("ev-bad-type", event_type="unknown_click")
    bad_household = _make_event("ev-bad-hh", household_id="unknown_household")

    redis = FakeRedis(
        [
            [
                ("2-0", {"payload": "{not-valid-json"}),
                ("2-1", {"payload": json.dumps(bad_event_type)}),
                ("2-2", {"payload": json.dumps(bad_household)}),
            ]
        ]
    )
    publisher = FakePublisher()
    dedup = SqlDedupStore(engine=_sqlite_engine(tmp_path, "dedup2.db"))
    bridge = RedisToKafkaBridge(redis_client=redis, publisher=publisher, dedup_store=dedup)

    stats = bridge.process_batch()

    assert stats == {"read": 3, "forwarded": 0, "deduplicated": 0, "dlq": 3, "failed": 0}
    assert [t for t, _, _ in publisher.published] == ["mobile.touch.dlq"] * 3
    assert [m for _, _, m in redis.acked] == ["2-0", "2-1", "2-2"]


def test_duplicate_event_id_skipped_and_acked(tmp_path: Path):
    ev = _make_event("ev-dup-001")
    redis = FakeRedis(
        [
            [
                ("3-0", {"payload": json.dumps(ev)}),
                ("3-1", {"payload": json.dumps(ev)}),
            ]
        ]
    )
    publisher = FakePublisher()
    dedup = SqlDedupStore(engine=_sqlite_engine(tmp_path, "dedup3.db"))
    bridge = RedisToKafkaBridge(redis_client=redis, publisher=publisher, dedup_store=dedup)

    stats = bridge.process_batch()

    assert stats == {"read": 2, "forwarded": 1, "deduplicated": 1, "dlq": 0, "failed": 0}
    assert len(publisher.published) == 1
    assert [m for _, _, m in redis.acked] == ["3-0", "3-1"]


def test_kafka_failure_releases_claim_and_leaves_pending(tmp_path: Path):
    ev = _make_event("ev-retry-001")
    redis = FakeRedis(
        [
            [("4-0", {"payload": json.dumps(ev)})],
            [("4-0", {"payload": json.dumps(ev)})],
        ]
    )
    publisher = FakePublisher(fail_once_for_topic="mobile.touch.events")
    dedup = SqlDedupStore(engine=_sqlite_engine(tmp_path, "dedup4.db"))
    bridge = RedisToKafkaBridge(redis_client=redis, publisher=publisher, dedup_store=dedup)

    first = bridge.process_batch()
    assert first == {"read": 1, "forwarded": 0, "deduplicated": 0, "dlq": 0, "failed": 1}
    assert redis.acked == []
    assert publisher.published == []

    second = bridge.process_batch()
    assert second == {"read": 1, "forwarded": 1, "deduplicated": 0, "dlq": 0, "failed": 0}
    assert len(publisher.published) == 1
    assert redis.acked == [("events:mobile:raw", "cg_redpanda_bridge", "4-0")]


def test_bronze_partitions_by_household_and_upserts_idempotently(tmp_path: Path):
    writer = FakeObjectWriter()
    staging = StagingEventRepository(engine=_sqlite_engine(tmp_path, "dwh.db"))
    processor = BronzeBatchProcessor(
        object_writer=writer,
        staging_repo=staging,
        serializer=lambda evs: json.dumps([e.model_dump() for e in evs]).encode("utf-8"),
    )

    batch = [
        _make_event("ev-fam-1", household_id="family_main"),
        _make_event("ev-sim-1", household_id="sim_benchmark"),
        _make_event("ev-fam-1", household_id="family_main"),  # duplicate within batch
        {"event_id": "bad"},  # invalid record
    ]

    first = processor.process_records(batch, batch_id="b001")
    assert first["received"] == 4
    assert first["valid"] == 2
    assert first["invalid"] == 1
    assert first["batch_dedup"] == 1
    assert first["files_written"] == 2
    assert first["staging_inserted"] == 2
    assert first["staging_skipped"] == 0
    assert sorted(writer.objects.keys()) == [
        "mobile_events/dt=2026-12-31/household_id=family_main/part-b001.parquet",
        "mobile_events/dt=2026-12-31/household_id=sim_benchmark/part-b001.parquet",
    ]

    fam_rows = json.loads(writer.objects["mobile_events/dt=2026-12-31/household_id=family_main/part-b001.parquet"])
    sim_rows = json.loads(writer.objects["mobile_events/dt=2026-12-31/household_id=sim_benchmark/part-b001.parquet"])
    assert [r["event_id"] for r in fam_rows] == ["ev-fam-1"]
    assert [r["event_id"] for r in sim_rows] == ["ev-sim-1"]

    # Re-processing identical batch must not double-insert into staging
    second = processor.process_records(batch[:2], batch_id="b002")
    assert second["staging_inserted"] == 0
    assert second["staging_skipped"] == 2
