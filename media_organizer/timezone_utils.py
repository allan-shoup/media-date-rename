"""Timezone detection and datetime localisation.

Priority for determining the capture timezone:
  1. GPS coordinates → named timezone via timezonefinder (full DST rules)
  2. OffsetTimeOriginal EXIF field → fixed UTC offset (correct for that moment)
  3. Default to America/Chicago
"""
from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from typing import Optional, Union
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from timezonefinder import TimezoneFinder

DEFAULT_TIMEZONE = 'America/Chicago'
_tf = TimezoneFinder()


def resolve_datetime(
    dt: Optional[datetime],
    gps_lat: Optional[float],
    gps_lon: Optional[float],
    utc_offset_str: Optional[str],
    source_is_utc: bool,
) -> Optional[datetime]:
    """Return a timezone-aware datetime in the timezone where the media was captured."""
    if dt is None:
        return None

    tz = _detect_timezone(gps_lat, gps_lon, utc_offset_str)

    if source_is_utc:
        # dt is UTC-aware (typical for video); convert to capture timezone
        return dt.astimezone(tz)

    if dt.tzinfo is not None:
        return dt.astimezone(tz)

    # Naive datetime represents local time at the capture location
    return dt.replace(tzinfo=tz)


def _detect_timezone(
    lat: Optional[float],
    lon: Optional[float],
    utc_offset_str: Optional[str],
) -> Union[ZoneInfo, timezone]:
    if lat is not None and lon is not None:
        tz_name = _tf.timezone_at(lat=lat, lng=lon)
        if tz_name:
            try:
                return ZoneInfo(tz_name)
            except ZoneInfoNotFoundError:
                pass

    if utc_offset_str:
        offset = _parse_utc_offset(utc_offset_str)
        if offset is not None:
            return timezone(offset)

    return ZoneInfo(DEFAULT_TIMEZONE)


def _parse_utc_offset(offset_str: str) -> Optional[timedelta]:
    m = re.match(r'^([+-])(\d{2}):(\d{2})$', offset_str.strip())
    if not m:
        return None
    sign = 1 if m.group(1) == '+' else -1
    return timedelta(hours=sign * int(m.group(2)), minutes=sign * int(m.group(3)))
