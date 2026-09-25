"""Main orchestration: scan, resolve, copy/move."""
from __future__ import annotations

import shutil
from pathlib import Path
from typing import Callable, Optional

from .metadata import ALL_MEDIA_EXTENSIONS, get_media_info
from .path_builder import build_destination, unique_path
from .timezone_utils import resolve_datetime


def organize(
    source_dir: Path,
    dest_dir: Path,
    subdir: str = 'Pictures/Online',
    move: bool = False,
    dry_run: bool = False,
    on_progress: Optional[Callable[[str], None]] = None,
) -> dict:
    """Scan source_dir recursively and copy/move media files into dest_dir.

    Returns a dict with keys 'processed', 'skipped', 'errors', each a list of
    (source_path, dest_path_or_reason) tuples.
    """
    results: dict = {'processed': [], 'skipped': [], 'errors': []}

    files = sorted(
        p for p in source_dir.rglob('*')
        if p.is_file() and p.suffix.lower() in ALL_MEDIA_EXTENSIONS
    )

    for file_path in files:
        try:
            info = get_media_info(file_path)
            dt = resolve_datetime(
                info.datetime_taken,
                info.gps_lat,
                info.gps_lon,
                info.utc_offset_str,
                info.source_is_utc,
            )

            if dt is None:
                results['skipped'].append((file_path, 'no datetime metadata'))
                _log(on_progress, f'SKIP  {file_path.name} — no datetime metadata')
                continue

            dest = unique_path(build_destination(dest_dir, dt, file_path.suffix, subdir))
            action = 'MOVE' if move else 'COPY'
            prefix = '[DRY] ' if dry_run else ''
            _log(on_progress, f'{prefix}{action}  {file_path}  ->  {dest}')

            if not dry_run:
                dest.parent.mkdir(parents=True, exist_ok=True)
                if move:
                    shutil.move(str(file_path), dest)
                else:
                    shutil.copy2(str(file_path), dest)

            results['processed'].append((file_path, dest))

        except Exception as exc:
            results['errors'].append((file_path, str(exc)))
            _log(on_progress, f'ERROR {file_path.name} — {exc}')

    return results


def _log(callback: Optional[Callable[[str], None]], msg: str) -> None:
    if callback:
        callback(msg)
