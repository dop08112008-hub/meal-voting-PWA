"""Daily Open-Meteo weather and Vietnamese Lunar/Solar calendar Bronze snapshot job."""

from __future__ import annotations

import argparse
import json
import logging
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import httpx

from ingestion.config import get_ingestion_settings
from ingestion.kafka_to_bronze import MinioObjectWriter

logger = logging.getLogger(__name__)
VN_TZ = timezone(timedelta(hours=7))


def _load_lunar_helper():
    """Reuse apps/api Vietnamese lunar conversion when running inside the monorepo."""
    repo_root = Path(__file__).resolve().parents[2]
    api_root = repo_root / "apps" / "api"
    if api_root.exists() and str(api_root) not in sys.path:
        sys.path.insert(0, str(api_root))
    from app.services.context import get_lunar_snapshot

    return get_lunar_snapshot


def _classify_weather_bucket(temp_c: float, rain_mm: float, weather_code: int) -> tuple[str, str]:
    is_rain = rain_mm >= 0.5 or weather_code in {51, 53, 55, 61, 63, 65, 80, 81, 82, 95, 96, 99}
    if is_rain or temp_c <= 26.0:
        return "rainy_cold", ("Trời mưa mát" if is_rain else "Trời mát mẻ")
    if temp_c >= 31.5:
        return "hot_weather", "Trời nắng nóng"
    return "mild", "Thời tiết dễ chịu"


def build_weather_snapshot(city: str, lat: float, lon: float, target_date: str) -> dict[str, Any]:
    url = (
        "https://api.open-meteo.com/v1/forecast"
        f"?latitude={lat}&longitude={lon}"
        "&current=temperature_2m,relative_humidity_2m,rain,weather_code"
        "&timezone=Asia%2FHo_Chi_Minh"
    )
    fetched_at = datetime.now(timezone.utc).isoformat()
    try:
        with httpx.Client(timeout=5.0) as client:
            resp = client.get(url)
            resp.raise_for_status()
            current = resp.json().get("current", {})
        temp_c = float(current.get("temperature_2m", 30.0))
        humidity = float(current.get("relative_humidity_2m", 72.0))
        rain_mm = float(current.get("rain", 0.0))
        weather_code = int(current.get("weather_code", 1))
        bucket, label = _classify_weather_bucket(temp_c, rain_mm, weather_code)
        return {
            "snapshot_date": target_date,
            "fetched_at": fetched_at,
            "city": city,
            "latitude": lat,
            "longitude": lon,
            "temp_c": round(temp_c, 1),
            "humidity": round(humidity),
            "rain_mm": round(rain_mm, 1),
            "weather_code": weather_code,
            "bucket": bucket,
            "label": label,
            "source": "open-meteo",
        }
    except Exception as exc:
        logger.warning("Open-Meteo request failed (%s); emitting fallback snapshot", exc)
        return {
            "snapshot_date": target_date,
            "fetched_at": fetched_at,
            "city": city,
            "latitude": lat,
            "longitude": lon,
            "temp_c": 30.0,
            "humidity": 75,
            "rain_mm": 0.0,
            "weather_code": 1,
            "bucket": "mild",
            "label": "Thời tiết ôn hòa",
            "source": "fallback",
        }


def build_lunar_snapshot(target_date: str) -> dict[str, Any]:
    get_lunar_snapshot = _load_lunar_helper()
    snap = dict(get_lunar_snapshot(target_date))
    snap["fetched_at"] = datetime.now(timezone.utc).isoformat()
    return snap


def main() -> None:
    parser = argparse.ArgumentParser(description="Write daily weather & lunar snapshots to Bronze bucket.")
    parser.add_argument("--date", help="Target date YYYY-MM-DD (defaults to today in Asia/Ho_Chi_Minh).")
    parser.add_argument("--dry-run", action="store_true", help="Print snapshots without uploading to MinIO.")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    settings = get_ingestion_settings()
    target_date = args.date or datetime.now(VN_TZ).strftime("%Y-%m-%d")

    weather = build_weather_snapshot(
        city=settings.weather_city,
        lat=settings.weather_lat,
        lon=settings.weather_lon,
        target_date=target_date,
    )
    lunar = build_lunar_snapshot(target_date)

    weather_key = f"weather_snapshots/dt={target_date}/snapshot.json"
    lunar_key = f"lunar_calendar/dt={target_date}/snapshot.json"

    if args.dry_run:
        print(json.dumps({"weather_key": weather_key, "weather": weather, "lunar_key": lunar_key, "lunar": lunar}, ensure_ascii=False, indent=2))
        return

    writer = MinioObjectWriter(
        endpoint_url=settings.minio_endpoint,
        access_key=settings.minio_access_key,
        secret_key=settings.minio_secret_key,
        bucket=settings.minio_bronze_bucket,
    )
    writer.put_bytes(weather_key, json.dumps(weather, ensure_ascii=False).encode("utf-8"), content_type="application/json")
    writer.put_bytes(lunar_key, json.dumps(lunar, ensure_ascii=False).encode("utf-8"), content_type="application/json")
    logger.info("Uploaded snapshots: %s, %s", weather_key, lunar_key)


if __name__ == "__main__":
    main()
