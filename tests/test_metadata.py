"""Tests for metadata extraction from photos and videos.

Photo metadata is read via Pillow (EXIF). Video metadata is read via ffprobe (subprocess).
Both are mocked in these tests so no real media files are required.
"""
import json
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from media_organizer.metadata import (
    MediaInfo,
    _dms_to_decimal,
    _first_stream_tag,
    _parse_exif_datetime,
    _parse_gps_ifd,
    _parse_gps_timestamp,
    _parse_video_datetime,
    _parse_video_gps,
    get_media_info,
)


class TestParseExifDatetime:
    """Tests for _parse_exif_datetime, which parses the EXIF date format 'YYYY:MM:DD HH:MM:SS'.

    EXIF uses colons as date separators (not hyphens), which differs from ISO 8601.
    The result is always a naive datetime — EXIF stores local time without timezone info.
    """

    def test_standard_format(self):
        """The canonical EXIF date string parses correctly."""
        assert _parse_exif_datetime('2019:02:09 21:56:13') == datetime(2019, 2, 9, 21, 56, 13)

    def test_strips_whitespace(self):
        """Leading/trailing whitespace is tolerated — some cameras pad the field."""
        assert _parse_exif_datetime('  2019:02:09 21:56:13  ') == datetime(2019, 2, 9, 21, 56, 13)

    def test_none_returns_none(self):
        """Missing EXIF tag (None) returns None rather than raising."""
        assert _parse_exif_datetime(None) is None

    def test_empty_string_returns_none(self):
        assert _parse_exif_datetime('') is None

    def test_wrong_separator_returns_none(self):
        """ISO 8601 format with hyphens is not valid EXIF and returns None."""
        assert _parse_exif_datetime('2019-02-09 21:56:13') is None

    def test_garbage_returns_none(self):
        """Completely invalid strings return None rather than raising ValueError."""
        assert _parse_exif_datetime('not-a-date') is None

    def test_midnight(self):
        """Midnight (00:00:00) parses without ambiguity."""
        assert _parse_exif_datetime('2021:01:01 00:00:00') == datetime(2021, 1, 1, 0, 0, 0)


class TestDmsToDecimal:
    """Tests for _dms_to_decimal, which converts GPS degrees/minutes/seconds to decimal degrees.

    Hemisphere reference (N/S/E/W) controls sign: S and W become negative.
    EXIF stores GPS as a tuple of three values (degrees, minutes, seconds).
    """

    def test_north_positive(self):
        """North latitude is positive decimal degrees."""
        assert _dms_to_decimal((41.0, 52.0, 57.72), 'N') == pytest.approx(41.8827, abs=0.0001)

    def test_south_negative(self):
        """South latitude is negative decimal degrees."""
        assert _dms_to_decimal((33.0, 52.0, 7.68), 'S') == pytest.approx(-33.8688, abs=0.0001)

    def test_east_positive(self):
        """East longitude is positive decimal degrees."""
        assert _dms_to_decimal((139.0, 39.0, 1.08), 'E') == pytest.approx(139.6503, abs=0.0001)

    def test_west_negative(self):
        """West longitude is negative decimal degrees."""
        assert _dms_to_decimal((87.0, 37.0, 23.88), 'W') == pytest.approx(-87.6233, abs=0.0001)

    def test_ref_with_surrounding_whitespace(self):
        """Hemisphere reference strings with whitespace are handled — some cameras include it."""
        assert _dms_to_decimal((41.0, 0.0, 0.0), ' N ') == pytest.approx(41.0)

    def test_equator(self):
        """Coordinates exactly on the equator produce 0.0."""
        assert _dms_to_decimal((0.0, 0.0, 0.0), 'N') == 0.0

    def test_prime_meridian(self):
        """Coordinates exactly on the prime meridian produce 0.0."""
        assert _dms_to_decimal((0.0, 0.0, 0.0), 'E') == 0.0


class TestParseGpsIfd:
    """Tests for _parse_gps_ifd, which extracts decimal lat/lon from the EXIF GPS IFD dict.

    The GPS IFD is a sub-dictionary accessed via exif.get_ifd(0x8825). Tag IDs within it
    are 0x0001-0x0004 for lat/lon ref and DMS values.
    """

    def test_chicago_north_west(self, gps_chicago):
        """Chicago coordinates (N, W) parse to positive lat, negative lon."""
        lat, lon = _parse_gps_ifd(gps_chicago)
        assert lat == pytest.approx(41.8827, abs=0.001)
        assert lon == pytest.approx(-87.6233, abs=0.001)

    def test_tokyo_north_east(self, gps_tokyo):
        """Tokyo coordinates (N, E) parse to positive lat, positive lon."""
        lat, lon = _parse_gps_ifd(gps_tokyo)
        assert lat == pytest.approx(35.6762, abs=0.001)
        assert lon == pytest.approx(139.6503, abs=0.001)

    def test_sydney_south_east(self, gps_sydney):
        """Sydney coordinates (S, E) parse to negative lat, positive lon."""
        lat, lon = _parse_gps_ifd(gps_sydney)
        assert lat == pytest.approx(-33.8688, abs=0.001)
        assert lon == pytest.approx(151.2093, abs=0.001)

    def test_empty_dict_returns_none_pair(self):
        """An image with no GPS tags returns (None, None) without raising."""
        assert _parse_gps_ifd({}) == (None, None)

    def test_none_returns_none_pair(self):
        """None IFD (tag absent from EXIF) returns (None, None)."""
        assert _parse_gps_ifd(None) == (None, None)

    def test_missing_latitude_returns_none_pair(self, gps_chicago):
        """Partial GPS data (no latitude DMS) is treated as unusable."""
        del gps_chicago[0x0002]
        assert _parse_gps_ifd(gps_chicago) == (None, None)

    def test_missing_longitude_returns_none_pair(self, gps_chicago):
        """Partial GPS data (no longitude DMS) is treated as unusable."""
        del gps_chicago[0x0004]
        assert _parse_gps_ifd(gps_chicago) == (None, None)


class TestParseGpsTimestamp:
    """Tests for _parse_gps_timestamp, which builds a UTC datetime from GPS tags 7 and 29.

    Used as a fallback when DateTimeOriginal is absent (e.g. Google Pixel Top Shot variants).
    GPSTimeStamp (tag 7) is always UTC; GPSDateStamp (tag 29) is the UTC date string.
    """

    def test_valid_gps_timestamp(self):
        """Standard GPS time and date tags produce a UTC-aware datetime."""
        gps_ifd = {0x0007: (19.0, 50.0, 38.0), 0x001D: '2026:05:19'}
        result = _parse_gps_timestamp(gps_ifd)
        assert result == datetime(2026, 5, 19, 19, 50, 38, tzinfo=timezone.utc)

    def test_result_is_utc_aware(self):
        """The returned datetime always carries UTC tzinfo."""
        gps_ifd = {0x0007: (0.0, 0.0, 0.0), 0x001D: '2020:01:01'}
        result = _parse_gps_timestamp(gps_ifd)
        assert result.tzinfo is timezone.utc

    def test_missing_time_stamp_returns_none(self):
        """Without GPSTimeStamp the function returns None rather than raising."""
        gps_ifd = {0x001D: '2026:05:19'}
        assert _parse_gps_timestamp(gps_ifd) is None

    def test_missing_date_stamp_returns_none(self):
        """Without GPSDateStamp the function returns None rather than raising."""
        gps_ifd = {0x0007: (19.0, 50.0, 38.0)}
        assert _parse_gps_timestamp(gps_ifd) is None

    def test_empty_ifd_returns_none(self):
        assert _parse_gps_timestamp({}) is None

    def test_invalid_date_format_returns_none(self):
        """A malformed date string returns None rather than raising ValueError."""
        gps_ifd = {0x0007: (19.0, 50.0, 38.0), 0x001D: '2026-05-19'}
        assert _parse_gps_timestamp(gps_ifd) is None


class TestParseVideoDatetime:
    """Tests for _parse_video_datetime, which parses ffprobe's creation_time field.

    ffprobe always returns creation_time in UTC, typically as ISO 8601 with a trailing 'Z'.
    The result is always a UTC-aware datetime.
    """

    def test_utc_with_microseconds(self):
        """Standard ffprobe format with microseconds and trailing Z."""
        result = _parse_video_datetime('2019-02-09T21:56:13.000000Z')
        assert result == datetime(2019, 2, 9, 21, 56, 13, tzinfo=timezone.utc)

    def test_utc_no_microseconds(self):
        """ISO 8601 without microseconds but with trailing Z."""
        result = _parse_video_datetime('2019-02-09T21:56:13Z')
        assert result == datetime(2019, 2, 9, 21, 56, 13, tzinfo=timezone.utc)

    def test_space_separated(self):
        """Some containers use a space instead of 'T' as the date-time separator."""
        result = _parse_video_datetime('2019-02-09 21:56:13')
        assert result == datetime(2019, 2, 9, 21, 56, 13, tzinfo=timezone.utc)

    def test_invalid_format_returns_none(self):
        """Unrecognised format returns None rather than raising."""
        assert _parse_video_datetime('not-a-date') is None

    def test_result_is_utc_aware(self):
        """The returned datetime always has UTC as its timezone."""
        result = _parse_video_datetime('2019-02-09T21:56:13Z')
        assert result.tzinfo is timezone.utc


class TestParseVideoGps:
    """Tests for _parse_video_gps, which extracts location from ffprobe tag dictionaries.

    Location is stored in ISO 6709 format, e.g. '+37.3861-122.0839+006.000/'.
    It may appear in the format-level tags or in a stream's tags.
    """

    def test_apple_iso6709_positive_negative(self):
        """Apple QuickTime location tag in the format-level tags (N hemisphere, W longitude)."""
        data = {
            'format': {'tags': {'com.apple.quicktime.location.ISO6709': '+37.3861-122.0839+006.000/'}},
            'streams': [],
        }
        lat, lon = _parse_video_gps(data)
        assert lat == pytest.approx(37.3861)
        assert lon == pytest.approx(-122.0839)

    def test_location_tag_in_stream(self):
        """Location tag present in a stream rather than the format block."""
        data = {
            'format': {'tags': {}},
            'streams': [{'tags': {'location': '+51.5074-000.1278/'}}],
        }
        lat, lon = _parse_video_gps(data)
        assert lat == pytest.approx(51.5074)
        assert lon == pytest.approx(-0.1278)

    def test_southern_eastern_hemisphere(self):
        """Negative latitude (S) and positive longitude (E) parse correctly."""
        data = {
            'format': {'tags': {'location': '-33.8688+151.2093/'}},
            'streams': [],
        }
        lat, lon = _parse_video_gps(data)
        assert lat == pytest.approx(-33.8688)
        assert lon == pytest.approx(151.2093)

    def test_no_location_tags(self):
        """Video with no location metadata returns (None, None)."""
        data = {'format': {'tags': {}}, 'streams': []}
        assert _parse_video_gps(data) == (None, None)


class TestFirstStreamTag:
    """Tests for _first_stream_tag, which searches stream tag dicts for a named key."""

    def test_returns_value_from_first_matching_stream(self):
        """When multiple streams carry the tag, the first one wins."""
        data = {
            'streams': [
                {'tags': {'creation_time': '2019-02-09T21:56:13Z'}},
                {'tags': {'creation_time': '2020-01-01T00:00:00Z'}},
            ]
        }
        assert _first_stream_tag(data, 'creation_time') == '2019-02-09T21:56:13Z'

    def test_returns_none_when_tag_absent(self):
        """Streams exist but none carry the requested tag."""
        data = {'streams': [{'tags': {'other': 'value'}}]}
        assert _first_stream_tag(data, 'creation_time') is None

    def test_returns_none_on_empty_streams(self):
        """No streams at all returns None."""
        assert _first_stream_tag({'streams': []}, 'creation_time') is None


class TestGetMediaInfo:
    """Integration tests for get_media_info, the public entry point for metadata extraction.

    Pillow's Image.open and subprocess.run are mocked so no real files or tools are needed.
    """

    def test_photo_with_full_exif(self, gps_chicago):
        """All three EXIF sources (datetime, GPS, UTC offset) are extracted correctly."""
        mock_exif = MagicMock()
        mock_exif.__bool__ = lambda self: True
        mock_exif.get.side_effect = lambda k: {
            0x9003: '2019:02:09 21:56:13',
            0x9011: '+05:30',
        }.get(k)
        mock_exif.get_ifd.return_value = gps_chicago

        mock_img = MagicMock()
        mock_img.getexif.return_value = mock_exif

        with patch('media_organizer.metadata.Image.open', return_value=mock_img):
            info = get_media_info(Path('test.jpg'))

        assert info.datetime_taken == datetime(2019, 2, 9, 21, 56, 13)
        assert info.gps_lat == pytest.approx(41.8827, abs=0.001)
        assert info.gps_lon == pytest.approx(-87.6233, abs=0.001)
        assert info.utc_offset_str == '+05:30'
        assert info.source_is_utc is False

    def test_photo_no_exif(self):
        """Photo with no EXIF data returns a MediaInfo with all fields None/False."""
        mock_img = MagicMock()
        mock_img.getexif.return_value = {}

        with patch('media_organizer.metadata.Image.open', return_value=mock_img):
            info = get_media_info(Path('test.jpg'))

        assert info.datetime_taken is None

    def test_photo_open_raises(self):
        """A corrupt or unreadable image returns a MediaInfo with None datetime."""
        with patch('media_organizer.metadata.Image.open', side_effect=OSError('corrupt')):
            info = get_media_info(Path('test.jpg'))
        assert info.datetime_taken is None

    def test_video_with_creation_time_and_gps(self):
        """ffprobe output with creation_time and Apple location tag is parsed fully."""
        ffprobe_out = json.dumps({
            'format': {
                'tags': {
                    'creation_time': '2019-02-09T21:56:13.000000Z',
                    'com.apple.quicktime.location.ISO6709': '+41.8827-087.6233/',
                }
            },
            'streams': [],
        })
        mock_proc = MagicMock()
        mock_proc.stdout = ffprobe_out

        with patch('media_organizer.metadata.subprocess.run', return_value=mock_proc):
            info = get_media_info(Path('clip.mp4'))

        assert info.datetime_taken == datetime(2019, 2, 9, 21, 56, 13, tzinfo=timezone.utc)
        assert info.source_is_utc is True
        assert info.gps_lat == pytest.approx(41.8827)

    def test_video_ffprobe_not_installed(self):
        """When ffprobe is absent, video files return a MediaInfo with None datetime."""
        with patch('media_organizer.metadata.subprocess.run', side_effect=FileNotFoundError()):
            info = get_media_info(Path('clip.mp4'))
        assert info.datetime_taken is None

    def test_video_ffprobe_timeout(self):
        """A ffprobe timeout returns None datetime rather than raising to the caller."""
        import subprocess
        with patch(
            'media_organizer.metadata.subprocess.run',
            side_effect=subprocess.TimeoutExpired('ffprobe', 30),
        ):
            info = get_media_info(Path('clip.mov'))
        assert info.datetime_taken is None

    def test_unsupported_extension_raises(self):
        """Non-media file extensions raise ValueError immediately."""
        with pytest.raises(ValueError, match='Unsupported'):
            get_media_info(Path('document.txt'))
