"""Integration-style tests for the organizer using mocked metadata.

get_media_info is patched throughout so these tests exercise the orchestration logic
(scan, resolve, copy/move, collision handling) without requiring real media files or
external tools like ffprobe.
"""
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import pytest

from media_organizer.metadata import MediaInfo
from media_organizer.organizer import organize


def _photo_info(lat=41.8827, lon=-87.6233):
    """MediaInfo for a Chicago photo taken 2019-02-09 21:56:13 local."""
    return MediaInfo(
        datetime_taken=datetime(2019, 2, 9, 21, 56, 13),
        gps_lat=lat,
        gps_lon=lon,
        source_is_utc=False,
    )


def _video_info():
    """MediaInfo for a video stamped 2019-02-09 21:56:13 UTC."""
    return MediaInfo(
        datetime_taken=datetime(2019, 2, 9, 21, 56, 13, tzinfo=timezone.utc),
        source_is_utc=True,
    )


class TestOrganizeCopy:
    """Tests for the default copy behaviour (move=False)."""

    def test_dry_run_copies_nothing(self, tmp_path):
        """dry_run=True logs the intended action but creates no files."""
        src = tmp_path / 'src'
        src.mkdir()
        (src / 'IMG_001.jpg').write_bytes(b'\xff\xd8\xff')

        messages = []
        with patch('media_organizer.organizer.get_media_info', return_value=_photo_info()):
            results = organize(src, tmp_path / 'dest', dry_run=True, on_progress=messages.append)

        assert len(results['processed']) == 1
        assert not any((tmp_path / 'dest').rglob('*.jpg'))
        assert any('[DRY]' in m for m in messages)

    def test_copy_creates_file_at_correct_path(self, tmp_path):
        """Output file lands at the expected YYYY/YYYY-MM-DD/YYYY-MM-DD_HHhMMmSS path."""
        src = tmp_path / 'src'
        src.mkdir()
        (src / 'IMG_001.jpg').write_bytes(b'\xff\xd8\xff')

        with patch('media_organizer.organizer.get_media_info', return_value=_photo_info()):
            results = organize(src, tmp_path / 'dest')

        assert len(results['processed']) == 1
        dest_files = list((tmp_path / 'dest').rglob('*.jpg'))
        assert len(dest_files) == 1
        assert dest_files[0].name == '2019-02-09_21h56m13.jpg'

    def test_copy_preserves_source_file(self, tmp_path):
        """Copy leaves the original file in place."""
        src = tmp_path / 'src'
        src.mkdir()
        photo = src / 'IMG_001.jpg'
        photo.write_bytes(b'\xff\xd8\xff')

        with patch('media_organizer.organizer.get_media_info', return_value=_photo_info()):
            organize(src, tmp_path / 'dest')

        assert photo.exists()


class TestOrganizeMove:
    """Tests for move=True, which removes the source after transferring."""

    def test_move_removes_source(self, tmp_path):
        """After a move, the source file is gone and the destination exists."""
        src = tmp_path / 'src'
        src.mkdir()
        photo = src / 'IMG_001.jpg'
        photo.write_bytes(b'\xff\xd8\xff')

        with patch('media_organizer.organizer.get_media_info', return_value=_photo_info()):
            organize(src, tmp_path / 'dest', move=True)

        assert not photo.exists()
        assert len(list((tmp_path / 'dest').rglob('*.jpg'))) == 1


class TestOrganizeSkipsAndErrors:
    """Tests for graceful handling of files that cannot be processed."""

    def test_skips_file_with_no_datetime(self, tmp_path):
        """A media file with no extractable datetime is added to 'skipped', not 'errors'."""
        src = tmp_path / 'src'
        src.mkdir()
        (src / 'IMG_001.jpg').write_bytes(b'\xff\xd8\xff')

        with patch('media_organizer.organizer.get_media_info', return_value=MediaInfo(datetime_taken=None)):
            results = organize(src, tmp_path / 'dest')

        assert len(results['skipped']) == 1
        assert len(results['processed']) == 0

    def test_records_error_on_exception(self, tmp_path):
        """An unexpected exception during processing is captured in 'errors', not re-raised."""
        src = tmp_path / 'src'
        src.mkdir()
        (src / 'IMG_001.jpg').write_bytes(b'\xff\xd8\xff')

        with patch('media_organizer.organizer.get_media_info', side_effect=RuntimeError('boom')):
            results = organize(src, tmp_path / 'dest')

        assert len(results['errors']) == 1
        assert len(results['processed']) == 0

    def test_skips_non_media_files(self, tmp_path):
        """Files with non-media extensions are ignored entirely — get_media_info is never called."""
        src = tmp_path / 'src'
        src.mkdir()
        (src / 'notes.txt').write_text('hello')
        (src / 'data.csv').write_text('a,b')

        with patch('media_organizer.organizer.get_media_info') as mock_info:
            results = organize(src, tmp_path / 'dest')

        mock_info.assert_not_called()
        assert len(results['processed']) == 0


class TestOrganizeCollisions:
    """Tests for timestamp collision handling when multiple files share the same capture time."""

    def test_three_files_same_timestamp_get_unique_names(self, tmp_path):
        """Three files with identical timestamps are renamed with _1, _2 suffixes.

        The first file keeps the bare name; subsequent files get incrementing counters.
        Processing order is deterministic because files are sorted before iteration.
        """
        src = tmp_path / 'src'
        src.mkdir()
        for i in range(3):
            (src / f'IMG_00{i}.jpg').write_bytes(b'\xff\xd8\xff')

        with patch('media_organizer.organizer.get_media_info', return_value=_photo_info()):
            results = organize(src, tmp_path / 'dest')

        assert len(results['processed']) == 3
        names = sorted(f.name for f in (tmp_path / 'dest').rglob('*.jpg'))
        assert names == [
            '2019-02-09_21h56m13.jpg',
            '2019-02-09_21h56m13_1.jpg',
            '2019-02-09_21h56m13_2.jpg',
        ]


class TestOrganizeScanning:
    """Tests for the source directory scan behaviour."""

    def test_scans_recursively(self, tmp_path):
        """Files in nested subdirectories are found and processed."""
        nested = tmp_path / 'src' / 'vacation' / 'day1'
        nested.mkdir(parents=True)
        (nested / 'IMG_001.jpg').write_bytes(b'\xff\xd8\xff')

        with patch('media_organizer.organizer.get_media_info', return_value=_photo_info()):
            results = organize(tmp_path / 'src', tmp_path / 'dest')

        assert len(results['processed']) == 1

    def test_handles_video_files(self, tmp_path):
        """Video files are processed with the same pipeline as photos."""
        src = tmp_path / 'src'
        src.mkdir()
        (src / 'clip.mp4').write_bytes(b'\x00\x00\x00\x20ftyp')

        with patch('media_organizer.organizer.get_media_info', return_value=_video_info()):
            results = organize(src, tmp_path / 'dest')

        assert len(results['processed']) == 1
        assert len(list((tmp_path / 'dest').rglob('*.mp4'))) == 1

    def test_mixed_photo_and_video(self, tmp_path):
        """A directory containing both photos and videos processes all files."""
        src = tmp_path / 'src'
        src.mkdir()
        (src / 'photo.jpg').write_bytes(b'\xff\xd8\xff')
        (src / 'video.mp4').write_bytes(b'\x00\x00\x00\x20ftyp')

        call_count = 0

        def mock_info(path):
            nonlocal call_count
            call_count += 1
            return _photo_info()

        with patch('media_organizer.organizer.get_media_info', side_effect=mock_info):
            results = organize(src, tmp_path / 'dest')

        assert call_count == 2
        assert len(results['processed']) == 2
