"""Tests for timezone detection and datetime resolution."""
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest

from media_organizer.timezone_utils import (
    DEFAULT_TIMEZONE,
    _detect_timezone,
    _parse_utc_offset,
    resolve_datetime,
)


class TestParseUtcOffset:
    """Tests for _parse_utc_offset, which converts '+HH:MM' strings to timedelta."""

    def test_positive_half_hour(self):
        """India Standard Time (+05:30) parses to 5h 30m."""
        assert _parse_utc_offset('+05:30') == timedelta(hours=5, minutes=30)

    def test_negative_whole_hour(self):
        """US Central Standard Time (-06:00) parses to -6h."""
        assert _parse_utc_offset('-06:00') == timedelta(hours=-6)

    def test_utc_zero(self):
        """UTC offset (+00:00) parses to zero timedelta."""
        assert _parse_utc_offset('+00:00') == timedelta(0)

    def test_negative_half_hour(self):
        """Marquesas Islands (-09:30) parses correctly with both negative components."""
        assert _parse_utc_offset('-09:30') == timedelta(hours=-9, minutes=-30)

    def test_strips_whitespace(self):
        """Leading/trailing whitespace is tolerated — EXIF values sometimes carry it."""
        assert _parse_utc_offset(' +05:30 ') == timedelta(hours=5, minutes=30)

    def test_missing_sign_returns_none(self):
        """A string without a leading +/- is not a valid ISO offset."""
        assert _parse_utc_offset('05:30') is None

    def test_invalid_format_returns_none(self):
        """Completely non-numeric strings return None rather than raising."""
        assert _parse_utc_offset('invalid') is None

    def test_empty_string_returns_none(self):
        assert _parse_utc_offset('') is None


class TestDetectTimezone:
    """Tests for _detect_timezone, which resolves a timezone from GPS coordinates or UTC offset.

    Priority order:
      1. GPS lat/lon  → named IANA timezone with full DST rules (most accurate)
      2. UTC offset   → fixed-offset timezone (correct for that moment, no DST knowledge)
      3. Default      → America/Chicago
    """

    def test_chicago_gps(self):
        """Coordinates in downtown Chicago resolve to America/Chicago."""
        tz = _detect_timezone(41.8827, -87.6233, None)
        assert str(tz) == 'America/Chicago'

    def test_tokyo_gps(self):
        """Coordinates in Tokyo resolve to Asia/Tokyo."""
        tz = _detect_timezone(35.6762, 139.6503, None)
        assert str(tz) == 'Asia/Tokyo'

    def test_london_gps(self):
        """Coordinates in London resolve to Europe/London."""
        tz = _detect_timezone(51.5074, -0.1278, None)
        assert str(tz) == 'Europe/London'

    def test_sydney_gps(self):
        """Coordinates in Sydney resolve to Australia/Sydney."""
        tz = _detect_timezone(-33.8688, 151.2093, None)
        assert str(tz) == 'Australia/Sydney'

    def test_fallback_to_utc_offset(self):
        """Without GPS, a valid UTC offset string produces a fixed-offset timezone."""
        tz = _detect_timezone(None, None, '+05:30')
        assert isinstance(tz, timezone)
        assert tz.utcoffset(None) == timedelta(hours=5, minutes=30)

    def test_fallback_to_default_timezone(self):
        """Without GPS or offset, falls back to America/Chicago."""
        tz = _detect_timezone(None, None, None)
        assert str(tz) == DEFAULT_TIMEZONE

    def test_bad_offset_falls_back_to_default(self):
        """An unparseable offset string is treated as absent and falls back to default."""
        tz = _detect_timezone(None, None, 'bad')
        assert str(tz) == DEFAULT_TIMEZONE

    def test_gps_takes_priority_over_offset(self):
        """GPS always wins over a UTC offset string, even when both are present.

        Here GPS points to Tokyo (Asia/Tokyo) while the offset suggests India (+05:30).
        GPS is preferred because it yields the named timezone with accurate DST rules.
        """
        tz = _detect_timezone(35.6762, 139.6503, '+05:30')
        assert str(tz) == 'Asia/Tokyo'


class TestResolveDatetime:
    """Tests for resolve_datetime, the top-level function that attaches a timezone to a datetime.

    Three input shapes are handled:
      - source_is_utc=True  → dt is UTC-aware (typical for video); converted to capture tz.
      - source_is_utc=False, dt naive → dt is local time at capture; capture tz is attached.
      - dt is None → returns None.
    """

    def test_none_input_returns_none(self):
        """No datetime in means no datetime out."""
        assert resolve_datetime(None, None, None, None, False) is None

    def test_utc_video_converted_to_capture_timezone(self):
        """UTC video timestamp is converted to local time at the capture location.

        ffprobe returns creation_time in UTC. This test confirms it becomes 09:00 JST
        when the GPS coordinates are in Tokyo (2019-02-09 00:00 UTC = 09:00 UTC+9).
        """
        dt_utc = datetime(2019, 2, 9, 0, 0, 0, tzinfo=timezone.utc)
        result = resolve_datetime(dt_utc, 35.6762, 139.6503, None, source_is_utc=True)
        assert result.hour == 9
        assert str(result.tzinfo) == 'Asia/Tokyo'

    def test_naive_photo_localized_with_gps(self):
        """A naive EXIF datetime is treated as local time at the GPS location.

        EXIF DateTimeOriginal stores local time without timezone info. We attach
        the timezone derived from GPS — the clock reading itself is unchanged.
        """
        dt_naive = datetime(2019, 2, 9, 21, 56, 13)
        result = resolve_datetime(dt_naive, 41.8827, -87.6233, None, source_is_utc=False)
        assert result.hour == 21
        assert result.minute == 56
        assert 'Chicago' in str(result.tzinfo)

    def test_naive_photo_with_offset_fallback(self):
        """Without GPS, the EXIF OffsetTimeOriginal field provides a fixed UTC offset."""
        dt_naive = datetime(2019, 2, 9, 21, 56, 13)
        result = resolve_datetime(dt_naive, None, None, '+05:30', source_is_utc=False)
        assert result.utcoffset() == timedelta(hours=5, minutes=30)

    def test_naive_photo_default_timezone(self):
        """Without GPS or offset, America/Chicago is used as the last-resort timezone."""
        dt_naive = datetime(2019, 2, 9, 21, 56, 13)
        result = resolve_datetime(dt_naive, None, None, None, source_is_utc=False)
        assert 'Chicago' in str(result.tzinfo)

    def test_chicago_cst_winter(self):
        """January in Chicago uses Central Standard Time (UTC-6)."""
        dt_naive = datetime(2019, 1, 15, 12, 0, 0)
        result = resolve_datetime(dt_naive, 41.8827, -87.6233, None, source_is_utc=False)
        assert result.utcoffset() == timedelta(hours=-6)

    def test_chicago_cdt_summer(self):
        """July in Chicago uses Central Daylight Time (UTC-5).

        Confirms that DST transitions are handled automatically when using a
        named IANA timezone rather than a fixed UTC offset.
        """
        dt_naive = datetime(2019, 7, 4, 12, 0, 0)
        result = resolve_datetime(dt_naive, 41.8827, -87.6233, None, source_is_utc=False)
        assert result.utcoffset() == timedelta(hours=-5)

    def test_tokyo_no_dst(self):
        """Japan does not observe DST, so the offset stays UTC+9 in both January and July."""
        for month in [1, 7]:
            dt_naive = datetime(2019, month, 15, 12, 0, 0)
            result = resolve_datetime(dt_naive, 35.6762, 139.6503, None, source_is_utc=False)
            assert result.utcoffset() == timedelta(hours=9)

    def test_result_is_always_aware(self):
        """resolve_datetime always returns a timezone-aware datetime, never a naive one."""
        dt_naive = datetime(2019, 6, 1, 10, 0, 0)
        result = resolve_datetime(dt_naive, None, None, None, source_is_utc=False)
        assert result.tzinfo is not None
