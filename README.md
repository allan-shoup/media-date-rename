# media-date-rename

Scans a folder for photos and videos and reorganizes them by capture date into a
`YYYY/YYYY-MM-DD/` hierarchy, reading the timestamp directly from file metadata.

```
/dest/Pictures/Online/
└── 2019/
    └── 2019-02-09/
        ├── 2019-02-09_21h56m13.jpg
        └── 2019-02-09_22h14m07.mov
```

## How it works

| Source | Timestamp field | Timezone source |
|---|---|---|
| JPEG / HEIC / TIFF | `DateTimeOriginal` (local time) | GPS → IANA tz, then `OffsetTimeOriginal`, then default |
| MP4 / MOV / AVI / … | `creation_time` via ffprobe (UTC) | GPS → IANA tz, then default |

**Timezone priority:**
1. GPS coordinates embedded in the file → exact IANA timezone name via `timezonefinder` → full DST rules applied automatically
2. EXIF `OffsetTimeOriginal` field → fixed UTC offset (correct for that moment, no DST inference needed)
3. Fall back to `America/Chicago`

Files with no usable timestamp are skipped and reported; they are never moved or deleted.

## Requirements

- Python 3.9+
- `ffprobe` (part of ffmpeg) for video metadata — photos work without it

```bash
sudo apt install ffmpeg
```

## Installation

Run the setup script from WSL — it creates a virtual environment and installs
the package and dev dependencies:

```bash
chmod +x /mnt/c/Dev/media-date-rename/setup.sh
/mnt/c/Dev/media-date-rename/setup.sh
```

Then activate the virtual environment in each new shell session:

```bash
source /mnt/c/Dev/media-date-rename/.venv/bin/activate
```

Or add it to `~/.zshrc` to keep it in your PATH permanently:

```bash
export PATH="/mnt/c/Dev/media-date-rename/.venv/bin:$PATH"
```

**Alternative — system-wide via pipx** (no manual activation needed):

```bash
sudo apt install pipx
pipx install -e /mnt/c/Dev/media-date-rename
```

## Usage

```
media-date-rename <source> <dest> [options]

positional arguments:
  source          Source directory to scan recursively
  dest            Destination base directory

options:
  --subdir PATH   Intermediate subdirectory (default: Pictures/Online)
  --move          Move files instead of copying
  --dry-run       Preview actions without writing anything
```

### Examples

Preview what would happen:
```bash
media-date-rename /mnt/d/Camera /mnt/d/Organized --dry-run
```

Copy into the standard folder structure:
```bash
media-date-rename /mnt/d/Camera /mnt/d/Organized
```

Move instead of copy, into a custom subdirectory:
```bash
media-date-rename /mnt/d/Camera /mnt/d/Organized --subdir Videos/Raw --move
```

During development, `python main.py` also works from the project root.

### Collision handling

When two files share the exact same timestamp, the first keeps the bare name
and subsequent files get a numeric suffix: `2019-02-09_21h56m13.jpg`,
`2019-02-09_21h56m13_1.jpg`, `2019-02-09_21h56m13_2.jpg`, …

## Project layout

```
media_organizer/
├── metadata.py        # Extract datetime + GPS from EXIF (Pillow) and video (ffprobe)
├── timezone_utils.py  # GPS → IANA timezone → DST-aware datetime
├── path_builder.py    # Build YYYY/YYYY-MM-DD/YYYY-MM-DD_HHhMMmSS paths
├── cli.py             # Argument parsing and entry point
└── organizer.py       # Orchestration: scan → resolve → copy/move

tests/
├── test_metadata.py        # Unit tests — metadata parsing
├── test_timezone_utils.py  # Unit tests — timezone and DST logic
├── test_path_builder.py    # Unit tests — path construction
├── test_organizer.py       # Unit tests — full pipeline (mocked)
├── test_integration.py     # Integration tests — real media files
├── conftest.py             # Fixtures and integration test harness
└── fixtures/               # Real media files + JSON sidecars (see tests/README.md)
```

## Development

Install with dev dependencies:
```bash
source .venv/bin/activate
pip install -e ".[dev]"
```

Run the unit tests (fast, no real files needed):
```bash
pytest tests/
```

Run the integration tests against real media files:
```bash
pytest -m integration -v
```

See [tests/README.md](tests/README.md) for how to add real-file fixtures.

Line added 2026-09-22.
