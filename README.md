# App Enshittification Review Ranker

Scrapes Google Play Store directly and shows three numbers side by side for
any app:

- **Overall** — the all-time average rating shown on the store listing
- **Last N reviews** — average of the most recent 50 or 200 reviews
- **Latest version** — average of reviews tagged with the most common
  version number found in that recent sample, plus how many reviews that's
  based on

The idea: star ratings shown on the Play Store are all-time averages, which
can hide recent decline (or improvement). Comparing all-time vs. recent vs.
latest-version surfaces that.

## Setup

```bash
pip install -r requirements.txt
python app.py
```

Open http://127.0.0.1:5000

## How it works

1. `/api/search?q=<query>&n=10` — searches Play Store, returns up to 10
   matching apps with their overall score (fast, single request per search).
2. Each app card then independently calls
   `/api/analyse/<appId>?sample=50|200`, which:
   - fetches app metadata (`overallScore`, `version`, `installs`, etc.)
   - fetches the newest 50 or 200 reviews
   - computes the average of that batch (`recentAvg`)
   - finds the most common app version in that batch and computes the
     average score just for reviews tagged with that version
     (`latestVersionAvg`)
   - returns deltas (`deltaRecent`, `deltaLatest`) versus the overall score

Cards render immediately with skeleton placeholders, then update in place
as each app's analysis resolves (parallel requests, no fixed order).

## Rate limiting & caching

- Backend in-memory cache, 1 hour TTL, keyed by query/app+sample size.
  Repeat searches don't hit the Play Store again.
- Frontend session cache — switching back and forth between already-seen
  apps at the same sample size is instant, no network call.
- Rate limits per IP: `/api/search` 20/min & 100/hr, `/api/analyse/`
  60/min & 150/hr, global default 30/min & 200/hr. Tuned so a normal
  search (10 parallel analyse calls) never trips the limiter, while
  still protecting against abuse/cost blowup on hosting.

## Input handling

- Search queries: stripped of control characters, capped at 100 chars.
- App IDs: allow-listed to `[a-zA-Z0-9._]`, capped at 200 chars.
- `n` and `sample` query params: parsed safely (invalid/out-of-range
  values fall back to defaults instead of erroring), `sample` snapped to
  exactly 50 or 200.
- Search results with a missing/null app ID are filtered out before
  they reach the frontend.

## Deployment (Railway)

Repo includes `Procfile` and `railway.toml`. Push to GitHub, then in
Railway: New Project → Deploy from GitHub repo → it auto-detects Python
and installs `requirements.txt`. Generate a public domain under
Settings → Networking.

`app.py` binds to `0.0.0.0` and reads `PORT` from the environment, so it
works both locally (defaults to 5000) and on Railway.

## Known limitations

- Google occasionally rate-limits or blocks scraper IPs — if a search or
  analysis fails outright, wait a bit and retry.
- "Latest version" average is based on whichever version is most common
  in the sampled batch, not necessarily the single most recently released
  version — for apps with low review volume this can be a small sample.
- No historical trend over time (e.g. week-by-week) — only a snapshot
  comparison at the moment you search.
