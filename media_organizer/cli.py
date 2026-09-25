"""Command-line interface entry point.

This module is referenced by pyproject.toml's [project.scripts] so that
'pip install -e .' or 'pipx install -e .' creates a 'media-date-rename' command.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .organizer import organize


def main() -> None:
    """Parse arguments and run the organizer."""
    parser = argparse.ArgumentParser(
        description=(
            'Organize media files by capture date into a YYYY/YYYY-MM-DD/ folder tree.\n\n'
            'Output: <dest>/<subdir>/YYYY/YYYY-MM-DD/YYYY-MM-DD_HHhMMmSS.ext\n'
            'Example: /mnt/photos/Pictures/Online/2019/2019-02-09/2019-02-09_21h56m13.jpg\n\n'
            'Requires ffprobe for video metadata: sudo apt install ffmpeg'
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument('source', type=Path, help='Source directory to scan recursively')
    parser.add_argument('dest', type=Path, help='Destination base directory')
    parser.add_argument(
        '--subdir', default='Pictures/Online', metavar='PATH',
        help='Subdirectory within dest (default: %(default)s)',
    )
    parser.add_argument('--move', action='store_true', help='Move files instead of copying')
    parser.add_argument('--dry-run', action='store_true', help='Preview actions without executing')
    args = parser.parse_args()

    if not args.source.is_dir():
        print(f'error: source not found: {args.source}', file=sys.stderr)
        sys.exit(1)

    results = organize(
        source_dir=args.source,
        dest_dir=args.dest,
        subdir=args.subdir,
        move=args.move,
        dry_run=args.dry_run,
        on_progress=print,
    )

    print(
        f'\n{len(results["processed"])} processed, '
        f'{len(results["skipped"])} skipped, '
        f'{len(results["errors"])} errors.'
    )

    if results['errors']:
        for path, msg in results['errors']:
            print(f'  error: {path.name}: {msg}', file=sys.stderr)
        sys.exit(1)
