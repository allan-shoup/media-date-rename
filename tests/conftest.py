"""Shared pytest fixtures and integration test harness.

Unit-test fixtures (GPS IFD dicts) are defined here as @pytest.fixture functions.

Integration test discovery works via pytest_generate_tests: any test function that
declares a 'real_fixture' parameter is automatically parametrized over every
FixturePair found under tests/fixtures/.  Each pair is a JSON sidecar file plus
its corresponding media file (same stem, extension stored in the JSON).
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
import pytest

# ---------------------------------------------------------------------------
# Integration fixture discovery
# ---------------------------------------------------------------------------

FIXTURES_DIR = Path(__file__).parent / 'fixtures'


@dataclass
class FixturePair:
    """One media file + its JSON sidecar describing what the pipeline should produce."""
    media_path: Path       # may not exist yet — test will skip with a clear message
    json_path: Path
    description: str
    complete: bool         # False = JSON template not yet filled in, test is skipped
    expected: dict

    @property
    def id(self) -> str:
        """Readable pytest ID: '<scenario>/<stem>', e.g. 'has_gps/iphone_chicago'."""
        return f'{self.json_path.parent.name}/{self.json_path.stem}'


def collect_fixture_pairs() -> list[FixturePair]:
    """Discover all FixturePairs by scanning FIXTURES_DIR for *.json sidecar files."""
    pairs: list[FixturePair] = []
    if not FIXTURES_DIR.exists():
        return pairs
    for json_path in sorted(FIXTURES_DIR.rglob('*.json')):
        try:
            meta = json.loads(json_path.read_text(encoding='utf-8'))
        except (json.JSONDecodeError, OSError):
            continue
        ext = meta.get('media_extension', '.jpg')
        pairs.append(FixturePair(
            media_path=json_path.with_suffix(ext),
            json_path=json_path,
            description=meta.get('description', json_path.stem),
            complete=meta.get('complete', False),
            expected=meta.get('expected', {}),
        ))
    return pairs


def pytest_generate_tests(metafunc):
    """Parametrize any test that declares 'real_fixture' over all discovered pairs."""
    if 'real_fixture' not in metafunc.fixturenames:
        return
    pairs = collect_fixture_pairs()
    if pairs:
        metafunc.parametrize('real_fixture', pairs, ids=[p.id for p in pairs])
    else:
        metafunc.parametrize(
            'real_fixture',
            [pytest.param(None, marks=pytest.mark.skip(reason='no fixture JSON files found'))],
            ids=['no_fixtures'],
        )


# ---------------------------------------------------------------------------
# Unit-test fixtures — GPS IFD dicts used by test_metadata.py
# ---------------------------------------------------------------------------

@pytest.fixture
def gps_chicago():
    """GPS IFD values for downtown Chicago (41.8827°N, 87.6233°W)."""
    return {
        0x0001: 'N',
        0x0002: (41.0, 52.0, 57.72),   # 41°52'57.72"N
        0x0003: 'W',
        0x0004: (87.0, 37.0, 23.88),   # 87°37'23.88"W
    }


@pytest.fixture
def gps_tokyo():
    """GPS IFD values for Tokyo (35.6762°N, 139.6503°E)."""
    return {
        0x0001: 'N',
        0x0002: (35.0, 40.0, 34.32),
        0x0003: 'E',
        0x0004: (139.0, 39.0, 1.08),
    }


@pytest.fixture
def gps_sydney():
    """GPS IFD values for Sydney (-33.8688°S, 151.2093°E)."""
    return {
        0x0001: 'S',
        0x0002: (33.0, 52.0, 7.68),
        0x0003: 'E',
        0x0004: (151.0, 12.0, 33.48),
    }
