# Tests

## Structure

```
tests/
├── conftest.py            # Shared fixtures and integration test harness
├── test_metadata.py       # Unit tests — EXIF and ffprobe parsing
├── test_timezone_utils.py # Unit tests — timezone detection and DST handling
├── test_path_builder.py   # Unit tests — path construction and collision handling
├── test_organizer.py      # Unit tests — full pipeline orchestration
├── test_integration.py    # Integration tests — real media files
└── fixtures/
    ├── has_gps/           # Photos with GPS coordinates embedded
    ├── no_gps_with_offset/# Photos without GPS but with OffsetTimeOriginal EXIF
    ├── no_gps_no_offset/  # Photos with neither — falls back to America/Chicago
    ├── video_utc/         # Videos whose timestamps arrive in UTC from ffprobe
    ├── dst_boundary/      # Photos taken near a DST transition (spring/fall)
    └── no_metadata/       # Files with no usable datetime — should be skipped
```

## Two kinds of tests

### Unit tests (`test_*.py` except `test_integration.py`)

All external dependencies are mocked — no real media files, no ffprobe, no
network access.  These run fast and are the default suite.

```bash
pytest tests/
```

### Integration tests (`test_integration.py`)

These run the real pipeline against actual camera files and verify that the
output filename, timezone, and UTC offset all match expectations.  They are
gated behind the `integration` mark so they don't run by default.

```bash
pytest -m integration -v
```

Each integration test is parametrized automatically over every fixture found
under `tests/fixtures/`.  A fixture is a pair of files with the same stem:

- **media file** — the actual photo or video (`.jpg`, `.mov`, etc.)
- **JSON sidecar** — documents what the pipeline should produce

The JSON sidecars are committed to git.  The media files are not (see
`.gitignore`) because camera files are large.

## Adding a new real-file test

1. **Pick a scenario folder** (or create a new one) under `tests/fixtures/`.

2. **Drop in the media file**, e.g.:
   ```
   tests/fixtures/has_gps/iphone_paris.jpg
   ```

3. **Edit the matching JSON sidecar** (create it if needed, using the same stem):
   ```json
   {
     "$schema": "../fixture.schema.json",
     "complete": true,
     "description": "iPhone 14 photo taken in Paris with GPS, summer 2023 (CEST = UTC+2)",
     "media_extension": ".jpg",
     "expected": {
       "result": "processed",
       "timezone": "Europe/Paris",
       "utc_offset_hours": 2,
       "output_filename": "2023-07-14_20h30m00.jpg"
     }
   }
   ```
   Field descriptions, validation rules, and the skipped-vs-failed behaviour are
   documented in [`fixtures/fixture.schema.json`](fixtures/fixture.schema.json).

4. **Run the integration suite** to confirm it passes:
   ```bash
   pytest -m integration -v
   ```

## Scenario guide

| Folder | What to put here |
|---|---|
| `has_gps` | Any photo or video whose metadata includes GPS coordinates. This is the highest-confidence path — timezone is derived from the exact capture location. |
| `no_gps_with_offset` | Camera (often a DSLR) that embeds a UTC offset in `OffsetTimeOriginal` but no GPS. Timezone is a fixed offset; DST is not resolvable beyond what the offset says. |
| `no_gps_no_offset` | Older camera with only `DateTimeOriginal` and no location data. The organizer falls back to `America/Chicago`. |
| `video_utc` | Any video file — `ffprobe` returns `creation_time` in UTC, which the pipeline converts using GPS if available or the default timezone. |
| `dst_boundary` | Files taken within an hour of a spring-forward or fall-back transition. These are the hardest cases; add one photo per transition direction per timezone you care about. |
| `no_metadata` | Files with EXIF stripped (e.g. after social media processing). Confirms the organizer records them as skipped rather than erroring. |
