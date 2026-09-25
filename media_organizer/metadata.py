"""Extract datetime and GPS coordinates from photo and video files."""
from __future__ import annotations

import json
import re
import subprocess
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from PIL import Image

try:
    import pillow_heif
    pillow_heif.register_heif_opener()
except ImportError:
    pass

PHOTO_EXTENSIONS = frozenset({
    '.jpg', '.jpeg', '.png', '.tiff', '.tif',
    '.heic', '.heif', '.raw', '.cr2', '.nef', '.arw', '.dng',
})
VIDEO_EXTENSIONS = frozenset({
    '.mp4', '.mov', '.avi', '.mkv', '.m4v',
    '.3gp', '.mts', '.m2ts', '.wmv', '.flv',
})
ALL_MEDIA_EXTENSIONS = PHOTO_EXTENSIONS | VIDEO_EXTENSIONS

# EXIF tag IDs
_TAG_DATETIME_ORIGINAL = 0x9003
_TAG_OFFSET_TIME_ORIGINAL = 0x9011
_TAG_GPS_IFD = 0x8825
_GPS_LATITUDE_REF = 0x0001
_GPS_LATITUDE = 0x0002
_GPS_LONGITUDE_REF = 0x0003
_GPS_LONGITUDE = 0x0004
_GPS_TIME_STAMP = 0x0007   # UTC time-of-day as (hours, minutes, seconds)
_GPS_DATE_STAMP = 0x001D   # UTC date as 'YYYY:MM:DD'


@dataclass
class MediaInfo:
    datetime_taken: Optional[datetime]  # naive = local; aware = has tz
    gps_lat: Optional[float] = None
    gps_lon: Optional[float] = None
    utc_offset_str: Optional[str] = None  # e.g. "+05:30" from OffsetTimeOriginal
    source_is_utc: bool = False           # True when datetime is already UTC (typical for video)


def get_media_info(path: Path) -> MediaInfo:
    ext = path.suffix.lower()
    if ext in PHOTO_EXTENSIONS:
        return _photo_info(path)
    if ext in VIDEO_EXTENSIONS:
        return _video_info(path)
    raise ValueError(f"Unsupported media extension: {ext}")


# ---------------------------------------------------------------------------
# Photo
# ---------------------------------------------------------------------------

def _photo_info(path: Path) -> MediaInfo:
    try:
        img = Image.open(path)
        exif = img.getexif()
    except Exception:
        return MediaInfo(datetime_taken=None)

    if not exif:
        return MediaInfo(datetime_taken=None)

    dt = _parse_exif_datetime(exif.get(_TAG_DATETIME_ORIGINAL))

    gps_ifd = exif.get_ifd(_TAG_GPS_IFD)
    lat, lon = _parse_gps_ifd(gps_ifd)

    offset_str = exif.get(_TAG_OFFSET_TIME_ORIGINAL)
    if not isinstance(offset_str, str):
        offset_str = None

    # Fall back to GPS timestamp (UTC) when DateTimeOriginal is absent.
    # DateTime (0x0132) is deliberately skipped — it reflects file-write time,
    # not capture time, and is unreliable (e.g. Google Pixel Top Shot variants).
    source_is_utc = False
    if dt is None and gps_ifd:
        dt = _parse_gps_timestamp(gps_ifd)
        source_is_utc = dt is not None

    return MediaInfo(
        datetime_taken=dt,
        gps_lat=lat,
        gps_lon=lon,
        utc_offset_str=offset_str,
        source_is_utc=source_is_utc,
    )


def _parse_exif_datetime(value) -> Optional[datetime]:
    if not value:
        return None
    try:
        return datetime.strptime(str(value).strip(), '%Y:%m:%d %H:%M:%S')
    except ValueError:
        return None


def _parse_gps_ifd(gps_ifd: dict) -> tuple[Optional[float], Optional[float]]:
    if not gps_ifd:
        return None, None
    try:
        lat_ref = gps_ifd.get(_GPS_LATITUDE_REF, '')
        lat_dms = gps_ifd.get(_GPS_LATITUDE)
        lon_ref = gps_ifd.get(_GPS_LONGITUDE_REF, '')
        lon_dms = gps_ifd.get(_GPS_LONGITUDE)
        if not (lat_dms and lon_dms):
            return None, None
        return _dms_to_decimal(lat_dms, lat_ref), _dms_to_decimal(lon_dms, lon_ref)
    except (TypeError, ZeroDivisionError, ValueError):
        return None, None


def _parse_gps_timestamp(gps_ifd: dict) -> Optional[datetime]:
    """Build a UTC datetime from GPSTimeStamp + GPSDateStamp.

    Used as a fallback when DateTimeOriginal is absent (e.g. Google Pixel Top Shot).
    GPSTimeStamp (tag 7) is UTC time-of-day; GPSDateStamp (tag 29) is the UTC date.
    """
    try:
        time_hms = gps_ifd.get(_GPS_TIME_STAMP)
        date_str = gps_ifd.get(_GPS_DATE_STAMP)
        if not (time_hms and date_str):
            return None
        h, m, s = (float(x) for x in time_hms)
        date = datetime.strptime(str(date_str).strip(), '%Y:%m:%d')
        return date.replace(hour=int(h), minute=int(m), second=int(s), tzinfo=timezone.utc)
    except (ValueError, TypeError):
        return None


def _dms_to_decimal(dms, ref: str) -> float:
    d, m, s = (float(x) for x in dms)
    decimal = d + m / 60.0 + s / 3600.0
    if str(ref).strip().upper() in ('S', 'W'):
        decimal = -decimal
    return decimal


# ---------------------------------------------------------------------------
# Video (requires ffprobe / ffmpeg installed)
# ---------------------------------------------------------------------------

def _video_info(path: Path) -> MediaInfo:
    try:
        proc = subprocess.run(
            [
                'ffprobe', '-v', 'quiet',
                '-print_format', 'json',
                '-show_format', '-show_streams',
                str(path),
            ],
            capture_output=True,
            text=True,
            timeout=30,
        )
        data = json.loads(proc.stdout)
    except (FileNotFoundError, subprocess.TimeoutExpired, json.JSONDecodeError, ValueError):
        return MediaInfo(datetime_taken=None)

    creation_time = (
        data.get('format', {}).get('tags', {}).get('creation_time')
        or _first_stream_tag(data, 'creation_time')
    )
    dt = _parse_video_datetime(creation_time) if creation_time else None
    lat, lon = _parse_video_gps(data)

    return MediaInfo(
        datetime_taken=dt,
        gps_lat=lat,
        gps_lon=lon,
        source_is_utc=True,
    )


def _first_stream_tag(data: dict, tag: str) -> Optional[str]:
    for stream in data.get('streams', []):
        val = stream.get('tags', {}).get(tag)
        if val:
            return val
    return None


def _parse_video_datetime(value: str) -> Optional[datetime]:
    """Parse ffprobe creation_time, which is always UTC."""
    value = value.strip()
    if value.endswith('Z'):
        value = value[:-1]
    for fmt in ('%Y-%m-%dT%H:%M:%S.%f', '%Y-%m-%dT%H:%M:%S', '%Y-%m-%d %H:%M:%S'):
        try:
            return datetime.strptime(value, fmt).replace(tzinfo=timezone.utc)
        except ValueError:
            continue
    return None


def _parse_video_gps(data: dict) -> tuple[Optional[float], Optional[float]]:
    """Parse ISO 6709 location from QuickTime/MP4 tags, e.g. '+37.3861-122.0839+006/'."""
    all_tags: list[dict] = [data.get('format', {}).get('tags', {})]
    all_tags += [s.get('tags', {}) for s in data.get('streams', [])]
    for tags in all_tags:
        for key, val in tags.items():
            if 'location' in key.lower() and isinstance(val, str):
                m = re.match(r'^([+-]\d+\.?\d*)([+-]\d+\.?\d*)', val)
                if m:
                    return float(m.group(1)), float(m.group(2))
    return None, None
