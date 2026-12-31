# Data Platform — Phase 2.1 (Streaming Ingestion & Bronze Lakehouse)

Lightweight local Data Engineering stack for **Hôm Nay Ăn Gì?**:

`Upstash / Local Redis Streams (events:mobile:raw)` → **`redis_to_kafka`** (`XREADGROUP` + `XACK` + Pydantic v1.0 validation + `event_id` dedup + DLQ) → **Redpanda** (`mobile.touch.events` / `mobile.touch.dlq`) → **`kafka_to_bronze`** → **MinIO** (`bronze/mobile_events/dt=YYYY-MM-DD/household_id=<id>/part-*.parquet`) + **PostgreSQL Analytical DWH** (`staging.mobile_events` with `PRIMARY KEY (event_id)`).

---

## Services & Ports

| Service | Host Port | Purpose |
| :--- | :--- | :--- |
| **Redpanda** | `19092` (Kafka), `9644` (Admin) | Lightweight Kafka-compatible broker (512 MB cap) |
| **Redpanda Console** | `8080` | Web UI for inspecting topics & DLQ |
| **MinIO** | `9000` (S3 API), `9001` (Console) | Local Lakehouse (`bronze`, `silver`, `gold` buckets) |
| **PostgreSQL DWH** | `5433` | Analytical DB (`raw` + `staging` schemas; avoids Phase 1 Postgres on `5432`) |

---

## Quick Start

### 1. Configure Environment

```powershell
Copy-Item data-platform\.env.example data-platform\.env
```

Update `SOURCE_REDIS_URL` to your Upstash `rediss://...` URI (or local Redis on `redis://localhost:6379/0`).

### 2. Start Core Infra (Redpanda + MinIO + Postgres DWH)

```powershell
docker compose -f data-platform\docker-compose.yml up -d
```

- Redpanda Console: `http://localhost:8080`
- MinIO Console: `http://localhost:9001` (default dev creds: `minioadmin` / `minioadmin123`)

### 3. Run Ingestion Workers

**Option A — Run in Docker (profile `workers`):**
```powershell
docker compose -f data-platform\docker-compose.yml --profile workers up --build -d
```

**Option B — Run locally on host:**
```powershell
cd data-platform
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r ingestion\requirements.txt

# One-shot dry checks
python -m ingestion.redis_to_kafka --once
python -m ingestion.kafka_to_bronze --once
python -m ingestion.context_snapshots --dry-run
```

---

## Step 2.2 — Silver Layer (On-Demand PySpark)

Transforms Bronze Parquet (`minio/bronze/mobile_events/...`) + optional weather/lunar snapshots into deduplicated, VN-timezone-normalized Silver Parquet (`minio/silver/mobile_events/...`) and idempotently upserts `silver.mobile_events` + `silver.session_metrics` in PostgreSQL DWH:

```powershell
# Build once
docker compose -f data-platform\docker-compose.yml --profile spark build spark-silver

# Run on-demand (all Bronze dates)
docker compose -f data-platform\docker-compose.yml --profile spark run --rm spark-silver

# Or filter a single date partition
docker compose -f data-platform\docker-compose.yml --profile spark run --rm spark-silver python -m spark.bronze_to_silver --date 2026-12-31
```

---

## Step 2.3 — Gold Star Schema & Data Quality (`dbt Core`)

Builds 5 Gold dimensions (`dim_member`, `dim_dish`, `dim_menu_combo`, `dim_date_lunar`, `dim_weather`), 5 Gold facts (`fact_touch_event`, `fact_meal_checkin`, `fact_menu_vote`, `fact_meal_outcome`, `fact_rec_serving_log`), schema DQ tests, and custom household isolation / Silver-to-Gold parity tests:

```powershell
# Build once
docker compose -f data-platform\docker-compose.yml --profile dbt build dbt-gold

# Build models + run all DQ tests
docker compose -f data-platform\docker-compose.yml --profile dbt run --rm dbt-gold dbt build
```

---

## Step 2.4 — Orchestration & BI (`Apache Airflow` + `Metabase`)

- **Airflow DAGs** (`airflow/dags/`):
  - `cooking_lakehouse_daily`: `drain_redis_to_kafka` → `write_kafka_to_bronze` → `capture_context_snapshots` → `run_pyspark_silver` → `run_dbt_gold_build` → `run_drift_check` (23:00 VN daily).
  - `cooking_ml_retrain`: `build_feature_store` → `train_and_evaluate_challenger` → `shadow_canary_cloud_sync` (manual / drift-triggered).
- **Metabase BI Queries** (`metabase/queries.sql`): Ready-to-paste SQL for eating habits & late arrivals, weather/lunar preferences, acceptance vs. cook override rate, and Champion vs. Challenger KPIs (all strictly isolated by `household_id`).

```powershell
# Optional Airflow UI (http://localhost:8081)
docker compose -f data-platform\docker-compose.yml --profile orchestration up -d

# Optional Metabase BI UI (http://localhost:3000, connect to postgres-dwh:5432 / cooking_dwh)
docker compose -f data-platform\docker-compose.yml --profile bi up -d
```

---

## Run Unit Tests (No Docker Required)

```powershell
pytest data-platform/tests -v
```
