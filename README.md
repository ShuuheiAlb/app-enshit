# Appenshit

### App Enshittification Review Tracker

**Live site: https://appenshit.up.railway.app**

Upon searching for an app, scrapes Google Play Store directly and shows three numbers side by side for
any app:

- **Overall** — the all-time average rating shown on the store listing
- **Last N reviews** — average of the most recent 40 (or 200) reviews
- **Latest version** — average of reviews tagged with the most common
  version number found in that recent sample, plus how many reviews that's
  based on

The idea: star ratings shown on the Play Store are all-time averages, which
can hide recent decline (or improvement). Comparing recent vs.
latest-version vs. all-time surfaces that.

## Setup

```bash
pip install -r requirements.txt
python app.py
```

Open http://127.0.0.1:5000

 
## Deploy
 
Railway from GitHub. Start command is in `railway.toml` (gunicorn, one worker, since the cache and rate limiter are in memory).
