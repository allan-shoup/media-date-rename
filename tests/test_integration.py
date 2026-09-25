"""Integration tests against real media files.

Each test is parametrized automatically over every FixturePair discovered under
tests/fixtures/.  A pair is a media file + its JSON sidecar.  Tests skip when:

  - The JSON is marked  'complete: false'  (template not yet filled in)
  - The media file is absent              (file not yet added to the fixture dir)

To add a new fixture:
  1. Drop the real media file into the appropriate tests/fixtures/<scenario>/ folder.
  2. Edit the matching .json sidecar — set 'complete': true and fill in 'expected'.
  3. Run:  pytest -m integration -v
"""
from __future__ import annotations

from pathlib import Path

import pytest

from media_organizer.metadata import get_media_info
from media_organizer.path_builder import build_destination
from media_organizer.timezone_utils import resolve_datetime


@pytest.mark.integration
def test_real_file(real_fixture, tmp_path):
    """Verify the full metadata → timezone → filename pipeline on a real media file.

    Checks three things for every 'processed' fixture:
      1. The IANA timezone name matches (e.g. 'America/Chicago').
      2. The UTC offset in hours matches (distinguishes CST from CDT, etc.).
      3. The output filename matches the expected 'YYYY-MM-DD_HHhMMmSS.ext' form.

    For 'skipped' fixtures (no datetime metadata), confirms no datetime is extracted.
    """
    pair = real_fixture  # may be None when no JSON files exist at all
    if pair is None:
        pytest.skip('no fixture files found')

    if not pair.complete:
        pytest.skip(
            f'fixture not yet complete — edit {pair.json_path.relative_to(Path(__file__).parent)}'
            " and set \"complete\": true"
        )

    if not pair.media_path.exists():
        pytest.skip(
            f'media file not provided: {pair.media_path.name}'
            f'  →  add it to {pair.media_path.parent}'
        )

    expected = pair.expected

    info = get_media_info(pair.media_path)
    dt = resolve_datetime(
        info.datetime_taken,
        info.gps_lat,
        info.gps_lon,
        info.utc_offset_str,
        info.source_is_utc,
    )

    # --- 'skipped' fixtures: confirm no usable datetime was found ---
    if expected['result'] == 'skipped':
        assert dt is None, (
            f'expected no datetime from {pair.media_path.name} but got {dt!r}'
        )
        return

    # --- 'processed' fixtures ---
    assert dt is not None, (
        f'expected a datetime from {pair.media_path.name} but none was extracted.\n'
        f'  raw datetime_taken={info.datetime_taken!r}\n'
        f'  gps=({info.gps_lat}, {info.gps_lon})'
    )

    assert str(dt.tzinfo) == expected['timezone'], (
        f"timezone mismatch for {pair.media_path.name}:\n"
        f"  got      {dt.tzinfo!r}\n"
        f"  expected {expected['timezone']!r}"
    )

    actual_offset = dt.utcoffset().total_seconds() / 3600
    assert actual_offset == expected['utc_offset_hours'], (
        f"UTC offset mismatch for {pair.media_path.name}:\n"
        f"  got      {actual_offset}h\n"
        f"  expected {expected['utc_offset_hours']}h  (confirms DST is applied correctly)"
    )

    dest = build_destination(tmp_path, dt, pair.media_path.suffix)
    assert dest.name == expected['output_filename'], (
        f"output filename mismatch for {pair.media_path.name}:\n"
        f"  got      {dest.name!r}\n"
        f"  expected {expected['output_filename']!r}"
    )
