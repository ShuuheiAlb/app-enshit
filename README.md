# App Enshittification Analyser

Scrapes Google Play Store directly, computes last-N-day average rating
from actual review timestamps, and compares to the all-time overall score.

## What it shows

| Field | Source |
|---|---|
| Overall score | `app()` → `score` field (Play Store all-time avg) |
| Total ratings | `app()` → `ratings` |
| Rating histogram | `app()` → `histogram` (1★–5★ breakdown) |
| Last-N-day avg | `reviews()` sorted by NEWEST, filtered to `at >= cutoff`, mean of `score` |
| Delta | `recent_avg − overall_score` |
| Version / last updated | `app()` → `version`, `lastUpdatedOn` |

The last-N-day average is computed by fetching up to N reviews (newest first),
stopping once review timestamps go past the cutoff date.

## Setup

```bash
pip install -r requirements.txt
python app.py
```

Then open: http://127.0.0.1:5000

## Usage

**Search tab**: Search for apps by name → select ones you want → Analyse Selected.
Compares multiple apps side by side, sorted by recent avg (real ranking).

**Direct tab**: Enter a Play Store app ID directly (e.g. `com.spotify.music`).
Good for known apps. Lets you set max reviews to fetch (more = slower but more accurate).

## API endpoints

```
GET /api/search?q=spotify&n=12
GET /api/analyse/com.spotify.music?days=30&max_reviews=1000
GET /api/analyse_batch?ids=com.spotify.music,com.reddit.frontpage&days=30
```

## Notes

- Google occasionally rate-limits or 403s — if it fails, wait a minute and retry.
- More reviews = more accurate last-N-day score but slower (each batch is up to 200).
- The `days` param can be 7, 30, 60, or 90.
- Runs on localhost only (127.0.0.1) — not exposed to network by default.
