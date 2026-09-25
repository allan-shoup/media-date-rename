"""Tests for destination path construction."""
from datetime import datetime
from pathlib import Path

import pytest

from media_organizer.path_builder import build_destination, unique_path


class TestBuildDestination:
    """Tests for build_destination, which maps a datetime to the canonical output path.

    Output format: <base>/<subdir>/YYYY/YYYY-MM-DD/YYYY-MM-DD_HHhMMmSS.<ext>
    """

    def test_canonical_example(self):
        """Matches the naming convention from the project specification."""
        dt = datetime(2019, 2, 9, 21, 56, 13)
        result = build_destination(Path('/output'), dt, '.jpg')
        assert result == Path('/output/Pictures/Online/2019/2019-02-09/2019-02-09_21h56m13.jpg')

    def test_extension_is_lowercased(self):
        """Uppercase extensions from cameras (e.g. .JPG) are normalised to lowercase."""
        dt = datetime(2019, 2, 9, 21, 56, 13)
        result = build_destination(Path('/output'), dt, '.JPG')
        assert result.suffix == '.jpg'

    def test_video_extension(self):
        """Video files use the same naming pattern as photos."""
        dt = datetime(2020, 6, 15, 8, 30, 0)
        result = build_destination(Path('/base'), dt, '.mp4')
        assert result.name == '2020-06-15_08h30m00.mp4'

    def test_custom_subdir(self):
        """The subdir parameter overrides the default 'Pictures/Online' prefix."""
        dt = datetime(2020, 6, 15, 8, 30, 0)
        result = build_destination(Path('/base'), dt, '.mp4', subdir='Videos/Raw')
        assert result == Path('/base/Videos/Raw/2020/2020-06-15/2020-06-15_08h30m00.mp4')

    def test_midnight(self):
        """Midnight (00:00:00) is represented as 00h00m00 without ambiguity."""
        dt = datetime(2021, 1, 1, 0, 0, 0)
        result = build_destination(Path('/out'), dt, '.png')
        assert '00h00m00' in result.name

    def test_year_is_directory_component(self):
        """The year appears as both a directory name and part of the date subdirectory."""
        dt = datetime(2023, 12, 31, 23, 59, 59)
        result = build_destination(Path('/out'), dt, '.jpg')
        assert '2023' in result.parts
        assert '2023-12-31' in result.parts

    def test_year_and_date_in_filename_match_parent_dirs(self):
        """The date in the filename is consistent with the containing directory names."""
        dt = datetime(2022, 8, 17, 14, 5, 3)
        result = build_destination(Path('/out'), dt, '.jpg')
        assert result.parent.name == '2022-08-17'
        assert result.parent.parent.name == '2022'
        assert result.name.startswith('2022-08-17_14h05m03')


class TestUniquePath:
    """Tests for unique_path, which avoids overwriting existing files by appending _N.

    When two media files share the same capture timestamp, they would otherwise collide.
    unique_path appends _1, _2, … to the stem until a free path is found.
    """

    def test_nonexistent_path_returned_unchanged(self, tmp_path):
        """When the path doesn't exist yet, it is returned as-is."""
        target = tmp_path / 'photo.jpg'
        assert unique_path(target) == target

    def test_existing_file_gets_counter_suffix(self, tmp_path):
        """First collision produces a _1 suffix."""
        target = tmp_path / 'photo.jpg'
        target.touch()
        assert unique_path(target) == tmp_path / 'photo_1.jpg'

    def test_counter_increments_past_existing_suffixed_files(self, tmp_path):
        """When _1 also exists, the counter advances to _2."""
        (tmp_path / 'photo.jpg').touch()
        (tmp_path / 'photo_1.jpg').touch()
        assert unique_path(tmp_path / 'photo.jpg') == tmp_path / 'photo_2.jpg'

    def test_extension_preserved_in_counter_variant(self, tmp_path):
        """The counter is inserted before the extension, not appended after it."""
        target = tmp_path / 'video.mp4'
        target.touch()
        result = unique_path(target)
        assert result.suffix == '.mp4'

    def test_multiple_gaps_skipped(self, tmp_path):
        """Counter keeps incrementing until a truly free path is found."""
        (tmp_path / 'photo.jpg').touch()
        (tmp_path / 'photo_1.jpg').touch()
        (tmp_path / 'photo_2.jpg').touch()
        assert unique_path(tmp_path / 'photo.jpg') == tmp_path / 'photo_3.jpg'
