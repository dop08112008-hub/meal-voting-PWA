"""On-demand PySpark job: MinIO Bronze Parquet -> MinIO Silver Parquet + Postgres DWH."""

from __future__ import annotations

import argparse
import json
import logging
import os
import tempfile
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import boto3
from pydantic_settings import BaseSettings, SettingsConfigDict

from spark.silver_repo import SilverRepository, normalize_weather_bucket

logger = logging.getLogger(__name__)
VN_TZ = timezone(timedelta(hours=7))
ALLOWED_HOUSEHOLDS = ("family_main", "sim_benchmark")


class SparkSilverSettings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore")

    minio_endpoint: str = "http://localhost:9000"
    minio_access_key: str = "minioadmin"
    minio_secret_key: str = "minioadmin123"
    minio_bronze_bucket: str = "bronze"
    minio_silver_bucket: str = "silver"
    dwh_database_url: str = "postgresql+psycopg://dwh:dwh_dev_password@localhost:5433/cooking_dwh"


def _create_s3_client(settings: SparkSilverSettings):
    return boto3.client(
        "s3",
        endpoint_url=settings.minio_endpoint,
        aws_access_key_id=settings.minio_access_key,
        aws_secret_access_key=settings.minio_secret_key,
        region_name="us-east-1",
    )


def _list_keys(s3, bucket: str, prefix: str) -> list[str]:
    keys: list[str] = []
    paginator = s3.get_paginator("list_objects_v2")
    for page in paginator.paginate(Bucket=bucket, Prefix=prefix):
        for obj in page.get("Contents", []):
            keys.append(obj["Key"])
    return sorted(keys)


def _download_bronze_inputs(
    s3,
    bucket: str,
    work_dir: Path,
    target_date: str | None = None,
) -> tuple[list[str], list[dict[str, Any]], list[dict[str, Any]]]:
    events_prefix = f"mobile_events/dt={target_date}/" if target_date else "mobile_events/"
    parquet_keys = [k for k in _list_keys(s3, bucket, events_prefix) if k.endswith(".parquet")]
    local_parquets: list[str] = []
    events_dir = work_dir / "bronze_events"
    events_dir.mkdir(parents=True, exist_ok=True)

    for idx, key in enumerate(parquet_keys):
        dest = events_dir / f"part_{idx:04d}.parquet"
        s3.download_file(bucket, key, str(dest))
        local_parquets.append(str(dest))

    weather_rows: list[dict[str, Any]] = []
    for key in _list_keys(s3, bucket, "weather_snapshots/"):
        if not key.endswith(".json"):
            continue
        raw = json.loads(s3.get_object(Bucket=bucket, Key=key)["Body"].read().decode("utf-8"))
        snap_date = raw.get("snapshot_date")
        if snap_date and (not target_date or snap_date == target_date):
            weather_rows.append(
                {
                    "snap_date": str(snap_date),
                    "weather_bucket": normalize_weather_bucket(raw.get("bucket")),
                }
            )

    lunar_rows: list[dict[str, Any]] = []
    for key in _list_keys(s3, bucket, "lunar_calendar/"):
        if not key.endswith(".json"):
            continue
        raw = json.loads(s3.get_object(Bucket=bucket, Key=key)["Body"].read().decode("utf-8"))
        snap_date = raw.get("solar_date")
        if snap_date and (not target_date or snap_date == target_date):
            lunar_rows.append(
                {
                    "snap_date": str(snap_date),
                    "is_vegetarian_day": bool(raw.get("is_vegetarian_day", False)),
                    "lunar_day": int(raw["lunar_day"]) if raw.get("lunar_day") is not None else None,
                    "lunar_month": int(raw["lunar_month"]) if raw.get("lunar_month") is not None else None,
                    "holiday_name": raw.get("holiday_name"),
                }
            )

    return local_parquets, weather_rows, lunar_rows


def _iso_vn(ts: datetime | None) -> str:
    if ts is None:
        return datetime.now(VN_TZ).isoformat()
    if ts.tzinfo is None:
        return ts.replace(tzinfo=VN_TZ).isoformat()
    return ts.astimezone(VN_TZ).isoformat()


def run_silver_job(target_date: str | None = None) -> dict[str, Any]:
    from pyspark.sql import SparkSession
    from pyspark.sql import functions as F
    from pyspark.sql.types import BooleanType, IntegerType, StringType, StructField, StructType
    from pyspark.sql.window import Window

    settings = SparkSilverSettings()
    s3 = _create_s3_client(settings)
    repo = SilverRepository(database_url=settings.dwh_database_url)
    run_id = uuid.uuid4().hex[:12]

    with tempfile.TemporaryDirectory(prefix="cooking_silver_") as tmp:
        work_dir = Path(tmp)
        local_parquets, weather_rows, lunar_rows = _download_bronze_inputs(
            s3, settings.minio_bronze_bucket, work_dir, target_date=target_date
        )
        if not local_parquets:
            logger.info("No Bronze parquet files found for target_date=%s", target_date)
            return {"bronze_files": 0, "silver_events": 0, "sessions": 0, "files_written": 0}

        spark = (
            SparkSession.builder.appName("cooking-bronze-to-silver")
            .master("local[2]")
            .config("spark.sql.session.timeZone", "Asia/Ho_Chi_Minh")
            .config("spark.driver.memory", "1g")
            .config("spark.sql.shuffle.partitions", "2")
            .config("spark.ui.enabled", "false")
            .getOrCreate()
        )
        spark.sparkContext.setLogLevel("WARN")

        try:
            raw_df = spark.read.parquet(*local_parquets)

            # 1. Enforce strict household isolation and parse VN timestamps
            base_df = (
                raw_df.filter(F.col("household_id").isin(*ALLOWED_HOUSEHOLDS))
                .withColumn("event_ts_vn", F.to_timestamp(F.col("client_ts")))
                .withColumn("event_date_str", F.date_format(F.col("event_ts_vn"), "yyyy-MM-dd"))
                .withColumn("event_hour", F.hour(F.col("event_ts_vn")).cast("smallint"))
                .withColumn(
                    "meal_slot_inferred",
                    F.when(F.col("event_hour") < 13, F.lit("lunch")).otherwise(F.lit("dinner")),
                )
            )

            # 2. Deduplicate by event_id keeping earliest event timestamp
            dedup_win = Window.partitionBy("event_id").orderBy(F.col("event_ts_vn").asc_nulls_last())
            dedup_df = (
                base_df.withColumn("_rn", F.row_number().over(dedup_win))
                .filter(F.col("_rn") == 1)
                .drop("_rn")
            )

            # 3. Extract behavioral metrics from JSON payload & compute session dwell time
            payload_col = F.col("payload_json") if "payload_json" in dedup_df.columns else F.lit("{}")
            enriched_df = (
                dedup_df.withColumn("payload", payload_col)
                .withColumn(
                    "dwell_ms",
                    F.coalesce(F.get_json_object(payload_col, "$.dwell_ms").cast("bigint"), F.lit(0)),
                )
                .withColumn(
                    "scroll_depth_pct",
                    F.get_json_object(payload_col, "$.max_scroll_pct").cast("double"),
                )
                .withColumn("menu_id", F.get_json_object(payload_col, "$.menu_id"))
            )

            session_win = Window.partitionBy("household_id", "session_id")
            enriched_df = enriched_df.withColumn("session_dwell_ms", F.sum("dwell_ms").over(session_win))

            # 4. Left-join optional daily weather and lunar context snapshots
            weather_schema = StructType(
                [
                    StructField("snap_date", StringType(), False),
                    StructField("weather_bucket", StringType(), False),
                ]
            )
            lunar_schema = StructType(
                [
                    StructField("snap_date", StringType(), False),
                    StructField("is_vegetarian_day", BooleanType(), False),
                    StructField("lunar_day", IntegerType(), True),
                    StructField("lunar_month", IntegerType(), True),
                    StructField("holiday_name", StringType(), True),
                ]
            )
            weather_df = spark.createDataFrame(weather_rows, schema=weather_schema)
            lunar_df = spark.createDataFrame(lunar_rows, schema=lunar_schema)

            silver_df = (
                enriched_df.join(weather_df, enriched_df.event_date_str == weather_df.snap_date, "left")
                .drop(weather_df.snap_date)
                .join(lunar_df, enriched_df.event_date_str == lunar_df.snap_date, "left")
                .drop(lunar_df.snap_date)
                .withColumn("weather_bucket", F.coalesce(F.col("weather_bucket"), F.lit("mild")))
                .withColumn("is_vegetarian_day", F.coalesce(F.col("is_vegetarian_day"), F.lit(False)))
                .select(
                    "event_id",
                    "household_id",
                    "member_id",
                    "session_id",
                    "meal_session_id",
                    "event_type",
                    "device_os",
                    "model_variant",
                    "schema_version",
                    "event_ts_vn",
                    F.col("event_date_str").alias("event_date"),
                    "event_hour",
                    "meal_slot_inferred",
                    "dwell_ms",
                    "session_dwell_ms",
                    "scroll_depth_pct",
                    "menu_id",
                    "weather_bucket",
                    "is_vegetarian_day",
                    "lunar_day",
                    "lunar_month",
                    "holiday_name",
                    "payload",
                )
            )
            silver_df.cache()

            # 5. Aggregate per-session behavioral metrics
            sessions_df = silver_df.groupBy("household_id", "session_id").agg(
                F.first("member_id", ignorenulls=True).alias("member_id"),
                F.min("event_date").alias("event_date"),
                F.first("device_os", ignorenulls=True).alias("device_os"),
                F.count("event_id").alias("event_count"),
                F.max("session_dwell_ms").alias("session_dwell_ms"),
                F.max("scroll_depth_pct").alias("max_scroll_pct"),
                F.max(F.when(F.col("event_type").isin("vote_cast", "vote_change"), F.lit(True)).otherwise(F.lit(False))).alias(
                    "had_vote"
                ),
                F.max(F.when(F.col("event_type").isin("wheel_spin", "wheel_accept"), F.lit(True)).otherwise(F.lit(False))).alias(
                    "had_wheel_spin"
                ),
                F.first("weather_bucket", ignorenulls=True).alias("weather_bucket"),
                F.min("event_ts_vn").alias("first_event_ts_vn"),
                F.max("event_ts_vn").alias("last_event_ts_vn"),
            )

            # 6. Write Silver Parquet partitioned by (event_date, household_id) and upload to MinIO
            out_dir = work_dir / "silver_out"
            silver_df.write.mode("overwrite").partitionBy("event_date", "household_id").parquet(str(out_dir))

            written_keys: list[str] = []
            for root, _dirs, files in os.walk(out_dir):
                part_files = [f for f in files if f.endswith(".parquet")]
                if not part_files:
                    continue
                rel = Path(root).relative_to(out_dir)
                # Extract event_date=<d>/household_id=<h>
                parts = {p.split("=", 1)[0]: p.split("=", 1)[1] for p in rel.parts if "=" in p}
                ev_date = parts.get("event_date", "unknown")
                hh_id = parts.get("household_id", "unknown")
                for idx, fname in enumerate(sorted(part_files)):
                    key = f"mobile_events/dt={ev_date}/household_id={hh_id}/part-{run_id}-{idx}.parquet"
                    s3.upload_file(str(Path(root) / fname), settings.minio_silver_bucket, key)
                    written_keys.append(key)

            # 7. Idempotently upsert Silver events & session metrics into Postgres DWH
            silver_rows = [
                {
                    **r.asDict(),
                    "event_ts_vn": _iso_vn(r["event_ts_vn"]),
                }
                for r in silver_df.collect()
            ]
            session_rows = [
                {
                    **r.asDict(),
                    "first_event_ts_vn": _iso_vn(r["first_event_ts_vn"]),
                    "last_event_ts_vn": _iso_vn(r["last_event_ts_vn"]),
                }
                for r in sessions_df.collect()
            ]

            event_stats = repo.upsert_silver_events(silver_rows)
            session_count = repo.upsert_session_metrics(session_rows)

            summary = {
                "bronze_files": len(local_parquets),
                "silver_events": len(silver_rows),
                "silver_events_inserted": event_stats["inserted"],
                "silver_events_skipped": event_stats["skipped"],
                "sessions_upserted": session_count,
                "files_written": len(written_keys),
                "written_keys": written_keys,
            }
            logger.info("silver_job_summary=%s", summary)
            return summary
        finally:
            spark.stop()


def main() -> None:
    parser = argparse.ArgumentParser(description="Run on-demand PySpark Bronze -> Silver transformation.")
    parser.add_argument("--date", help="Optional YYYY-MM-DD partition filter (default: all Bronze dates).")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    run_silver_job(target_date=args.date)


if __name__ == "__main__":
    main()
