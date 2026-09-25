"""Build destination file paths from a datetime."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path


def build_destination(
    base_dir: Path,
    dt: datetime,
    suffix: str,
    subdir: str = 'Pictures/Online',
) -> Path:
    """Return the canonical destination path for a media file.

    Example: /output/Pictures/Online/2019/2019-02-09/2019-02-09_21h56m13.jpg
    """
    year = dt.strftime('%Y')
    date = dt.strftime('%Y-%m-%d')
    time = dt.strftime('%Hh%Mm%S')
    filename = f'{date}_{time}{suffix.lower()}'
    return base_dir / subdir / year / date / filename


def unique_path(path: Path) -> Path:
    """Return path unchanged if it doesn't exist; otherwise append _1, _2, …"""
    if not path.exists():
        return path
    stem, suffix, parent = path.stem, path.suffix, path.parent
    n = 1
    while True:
        candidate = parent / f'{stem}_{n}{suffix}'
        if not candidate.exists():
            return candidate
        n += 1
