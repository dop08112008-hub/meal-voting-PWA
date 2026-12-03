import math
import time
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx

from app.core.config import Settings

VN_TZ = timezone(timedelta(hours=7))

_WEATHER_CACHE: dict[str, tuple[float, dict[str, Any]]] = {}
_CACHE_TTL_SECONDS = 3600

# Minimal accurate Solar-to-Lunar conversion for Vietnam (UTC+7), adapted from Ho Ngoc Duc's algorithm
_PI = math.pi


def _jd_from_date(dd: int, mm: int, yy: int) -> int:
    a = (14 - mm) // 12
    y = yy + 4800 - a
    m = mm + 12 * a - 3
    jd = dd + (153 * m + 2) // 5 + 365 * y + y // 4 - y // 100 + y // 400 - 32045
    if jd < 2299161:
        jd = dd + (153 * m + 2) // 5 + 365 * y + y // 4 - 32083
    return jd


def _new_moon(k: int) -> float:
    t = k / 1236.85
    t2 = t * t
    t3 = t2 * t
    dr = _PI / 180.0
    jd1 = 2415020.75933 + 29.53058868 * k + 0.0001178 * t2 - 0.000000155 * t3
    jd1 += 0.00033 * math.sin((166.56 + 132.87 * t - 0.009173 * t2) * dr)
    m = 359.2242 + 29.10535608 * k - 0.0000333 * t2 - 0.00000347 * t3
    mpr = 306.0253 + 385.81691806 * k + 0.0107306 * t2 + 0.00001236 * t3
    f = 21.2964 + 390.67050646 * k - 0.0016528 * t2 - 0.00000239 * t3
    c1 = (0.1734 - 0.000393 * t) * math.sin(m * dr) + 0.0021 * math.sin(2 * dr * m)
    c1 -= 0.4068 * math.sin(mpr * dr) + 0.0161 * math.sin(dr * 2 * mpr)
    c1 -= 0.0004 * math.sin(dr * 3 * mpr)
    c1 += 0.0104 * math.sin(dr * 2 * f) - 0.0051 * math.sin(dr * (m + mpr))
    c1 -= 0.0074 * math.sin(dr * (m - mpr)) + 0.0004 * math.sin(dr * (2 * f + m))
    c1 -= 0.0004 * math.sin(dr * (2 * f - m)) - 0.0006 * math.sin(dr * (2 * f + mpr))
    c1 += 0.0010 * math.sin(dr * (2 * f - mpr)) + 0.0005 * math.sin(dr * (2 * mpr + m))
    if t < -11:
        delta_t = 0.001 + 0.000839 * t + 0.0002261 * t2 - 0.00000845 * t3 - 0.000000081 * t * t3
    else:
        delta_t = -0.000278 + 0.000265 * t + 0.000262 * t2
    return jd1 + c1 - delta_t


def _sun_longitude(jdn: float) -> int:
    t = (jdn - 2451545.0) / 36525.0
    t2 = t * t
    dr = _PI / 180.0
    m = 357.52910 + 35999.05030 * t - 0.0001559 * t2 - 0.00000048 * t * t2
    l0 = 280.46645 + 36000.76983 * t + 0.0003032 * t2
    dl = (1.914600 - 0.004817 * t - 0.000014 * t2) * math.sin(dr * m)
    dl += (0.019993 - 0.000101 * t) * math.sin(dr * 2 * m) + 0.000290 * math.sin(dr * 3 * m)
    l = (l0 + dl) * dr
    l = l - _PI * 2 * math.floor(l / (_PI * 2))
    return int(math.floor(l / _PI * 6))


def _get_new_moon_day(k: int, tz: int = 7) -> int:
    return int(math.floor(_new_moon(k) + 0.5 + tz / 24.0))


def _get_sun_longitude(day_number: int, tz: int = 7) -> int:
    return _sun_longitude(day_number - 0.5 - tz / 24.0)


def _get_lunar_month_11(yy: int, tz: int = 7) -> int:
    off = _jd_from_date(31, 12, yy) - 2415021
    k = int(off / 29.530588853)
    nm = _get_new_moon_day(k, tz)
    if _get_sun_longitude(nm, tz) >= 9:
        nm = _get_new_moon_day(k - 1, tz)
    return nm


def _get_leap_month_offset(a11: int, tz: int = 7) -> int:
    k = int((a11 - 2415021.076998695) / 29.530588853 + 0.5)
    last = 0
    i = 1
    arc = _get_sun_longitude(_get_new_moon_day(k + i, tz), tz)
    while True:
        last = arc
        i += 1
        arc = _get_sun_longitude(_get_new_moon_day(k + i, tz), tz)
        if arc == last or i == 14:
            break
    return i - 1


def solar_to_lunar_vn(dd: int, mm: int, yy: int) -> tuple[int, int, int, bool]:
    tz = 7
    day_number = _jd_from_date(dd, mm, yy)
    k = int((day_number - 2415021.076998695) / 29.530588853)
    month_start = _get_new_moon_day(k + 1, tz)
    if month_start > day_number:
        month_start = _get_new_moon_day(k, tz)
    a11 = _get_lunar_month_11(yy, tz)
    b11 = a11
    if a11 >= month_start:
        lunar_year = yy
        a11 = _get_lunar_month_11(yy - 1, tz)
    else:
        lunar_year = yy + 1
        b11 = _get_lunar_month_11(yy + 1, tz)
    lunar_day = day_number - month_start + 1
    diff = int((month_start - a11) / 29)
    lunar_leap = False
    lunar_month = diff + 11
    if b11 - a11 > 365:
        leap_month_diff = _get_leap_month_offset(a11, tz)
        if diff >= leap_month_diff:
            lunar_month = diff + 10
            if diff == leap_month_diff:
                lunar_leap = True
    if lunar_month > 12:
        lunar_month -= 12
    if lunar_month >= 11 and diff < 4:
        lunar_year -= 1
    return lunar_day, lunar_month, lunar_year, lunar_leap


VN_SOLAR_HOLIDAYS = {
    (1, 1): "Tết Dương lịch",
    (30, 4): "Giải phóng miền Nam",
    (1, 5): "Quốc tế Lao động",
    (2, 9): "Quốc khánh",
}

VN_LUNAR_HOLIDAYS = {
    (1, 1): "Mùng 1 Tết Nguyên Đán",
    (15, 1): "Rằm tháng Giêng",
    (10, 3): "Giỗ Tổ Hùng Vương",
    (15, 4): "Lễ Phật Đản",
    (5, 5): "Tết Đoan Ngọ",
    (15, 7): "Lễ Vu Lan",
    (15, 8): "Tết Trung Thu",
    (23, 12): "Ông Công Ông Táo",
}

WEEKDAY_NAMES_VN = [
    "Thứ Hai",
    "Thứ Ba",
    "Thứ Tư",
    "Thứ Năm",
    "Thứ Sáu",
    "Thứ Bảy",
    "Chủ Nhật",
]


def get_vn_now() -> datetime:
    return datetime.now(VN_TZ)


def get_default_meal_slot(now: datetime | None = None) -> str:
    dt = now or get_vn_now()
    return "lunch" if dt.hour < 13 else "dinner"


def get_lunar_snapshot(meal_date: str) -> dict[str, Any]:
    dt = datetime.strptime(meal_date, "%Y-%m-%d")
    l_day, l_month, l_year, l_leap = solar_to_lunar_vn(dt.day, dt.month, dt.year)
    holiday_name = VN_LUNAR_HOLIDAYS.get((l_day, l_month)) or VN_SOLAR_HOLIDAYS.get((dt.day, dt.month))
    is_mung_1 = l_day == 1
    is_ram = l_day == 15
    return {
        "solar_date": meal_date,
        "weekday": WEEKDAY_NAMES_VN[dt.weekday()],
        "is_weekend": dt.weekday() >= 5,
        "lunar_day": l_day,
        "lunar_month": l_month,
        "lunar_year": l_year,
        "is_leap_month": l_leap,
        "is_mung_1": is_mung_1,
        "is_ram": is_ram,
        "is_vegetarian_day": is_mung_1 or is_ram,
        "holiday_name": holiday_name,
        "label": f"{l_day}/{l_month} Âm lịch" + (" (Rằm)" if is_ram else " (Mùng 1)" if is_mung_1 else ""),
    }


def _classify_weather_bucket(temp_c: float, rain_mm: float, weather_code: int) -> tuple[str, str]:
    is_rain = rain_mm >= 0.5 or weather_code in {
        51, 53, 55, 61, 63, 65, 80, 81, 82, 95, 96, 99
    }
    if is_rain or temp_c <= 26.0:
        label = "Trời mưa mát" if is_rain else "Trời mát mẻ"
        return "rainy_cold", label
    if temp_c >= 31.5:
        return "hot_weather", "Trời nắng nóng"
    return "mild", "Thời tiết dễ chịu"


async def fetch_weather_snapshot(settings: Settings) -> dict[str, Any]:
    cache_key = f"{settings.weather_lat}:{settings.weather_lon}"
    now_ts = time.time()
    cached = _WEATHER_CACHE.get(cache_key)
    if cached and (now_ts - cached[0]) < _CACHE_TTL_SECONDS:
        return cached[1]

    url = (
        "https://api.open-meteo.com/v1/forecast"
        f"?latitude={settings.weather_lat}&longitude={settings.weather_lon}"
        "&current=temperature_2m,relative_humidity_2m,rain,weather_code"
        "&timezone=Asia%2FHo_Chi_Minh"
    )
    try:
        async with httpx.AsyncClient(timeout=3.5) as client:
            resp = await client.get(url)
            resp.raise_for_status()
            data = resp.json()
            current = data.get("current", {})
            temp_c = float(current.get("temperature_2m", 30.0))
            humidity = float(current.get("relative_humidity_2m", 72.0))
            rain_mm = float(current.get("rain", 0.0))
            weather_code = int(current.get("weather_code", 1))
            bucket, label = _classify_weather_bucket(temp_c, rain_mm, weather_code)
            snapshot = {
                "city": settings.weather_city,
                "temp_c": round(temp_c, 1),
                "humidity": round(humidity),
                "rain_mm": round(rain_mm, 1),
                "weather_code": weather_code,
                "bucket": bucket,
                "label": label,
                "source": "open-meteo",
            }
            _WEATHER_CACHE[cache_key] = (now_ts, snapshot)
            return snapshot
    except Exception:
        return {
            "city": settings.weather_city,
            "temp_c": 30.0,
            "humidity": 75,
            "rain_mm": 0.0,
            "weather_code": 1,
            "bucket": "mild",
            "label": "Thời tiết ôn hòa",
            "source": "fallback",
        }
