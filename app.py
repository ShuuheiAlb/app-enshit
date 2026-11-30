"""
Enshittification Analyser — Flask backend
"""

import logging
import os
import re
import time
import requests
from threading import Lock

from flask import Flask, jsonify, render_template, request
from flask_cors import CORS
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from google_play_scraper import Sort, app as gplay_app, reviews, search

logging.basicConfig(level=logging.INFO)
log = logging.getLogger(__name__)

flask_app = Flask(__name__)
CORS(flask_app)

# ── Rate limiting ──────────────────────────────────────────────────────────────
from werkzeug.middleware.proxy_fix import ProxyFix
flask_app.wsgi_app = ProxyFix(flask_app.wsgi_app, x_for=1)

limiter = Limiter(
    get_remote_address,
    app=flask_app,
    default_limits=["200 per hour", "30 per minute"],
    storage_uri="memory://",
)

global_limiter = limiter.shared_limit(
    "600 per hour; 60 per minute",
    scope="play_store",
    key_func=lambda: "global",
)


# ── In-memory cache ────────────────────────────────────────────────────────────
_cache: dict = {}
_cache_lock = Lock()
CACHE_TTL = 3600  # 1 hour


def _cache_get(key: str):
    with _cache_lock:
        entry = _cache.get(key)
        if entry and (time.time() - entry["ts"]) < CACHE_TTL:
            return entry["data"]
        return None


def _cache_set(key: str, data: dict):
    with _cache_lock:
        _cache[key] = {"data": data, "ts": time.time()}


# ── Input sanitisation ─────────────────────────────────────────────────────────

def _sanitise_app_id(app_id: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9._]", "", app_id)
    if not cleaned or len(cleaned) > 200:
        raise ValueError("Invalid app ID")
    return cleaned


def _sanitise_query(q: str) -> str:
    if not q or len(q.strip()) == 0:
        raise ValueError("Empty query")
    if len(q) > 100:
        raise ValueError("Query too long")
    return re.sub(r"[\x00-\x1f\x7f]", "", q).strip()


def _sanitise_int(val, default: int, min_val: int, max_val: int) -> int:
    try:
        return max(min_val, min(int(val), max_val))
    except (ValueError, TypeError):
        return default


# ── Core data fetching ─────────────────────────────────────────────────────────

def _fetch_recent(app_id: str, count: int) -> dict:
    result, _ = reviews(
        app_id,
        lang="en",
        country="us",
        sort=Sort.NEWEST,
        count=count,
    )

    if not result:
        return {"avg": None, "count": 0, "latestVersion": None, "distribution": {}}

    scores = [r["score"] for r in result if r.get("score")]
    avg = round(sum(scores) / len(scores), 2) if scores else None

    versions = [r.get("reviewCreatedVersion") for r in result if r.get("reviewCreatedVersion")]
    latest_version = max(set(versions), key=versions.count) if versions else None

    latest_scores = [
        r["score"] for r in result
        if r.get("reviewCreatedVersion") == latest_version and r.get("score")
    ]
    latest_avg = round(sum(latest_scores) / len(latest_scores), 2) if latest_scores else None

    dist = {1: 0, 2: 0, 3: 0, 4: 0, 5: 0}
    for s in scores:
        dist[int(s)] = dist.get(int(s), 0) + 1

    return {
        "avg": avg,
        "count": len(scores),
        "latestVersion": latest_version,
        "latestVersionAvg": latest_avg,
        "latestVersionCount": len(latest_scores),
        "distribution": dist,
    }


def _build_result(app_id: str, meta: dict, recent: dict, sample_size: int) -> dict:
    overall = meta.get("score")
    recent_avg = recent.get("avg")
    latest_avg = recent.get("latestVersionAvg")

    delta_recent = round(recent_avg - overall, 2) if (overall and recent_avg) else None
    delta_latest = round(latest_avg - overall, 2) if (overall and latest_avg) else None

    histogram = meta.get("histogram") or [0, 0, 0, 0, 0]

    return {
        "appId":              app_id,
        "title":              meta.get("title"),
        "developer":          meta.get("developer"),
        "icon":               meta.get("icon"),
        "genre":              meta.get("genre"),
        "version":            meta.get("version"),
        "lastUpdated":        meta.get("lastUpdatedOn"),
        "installs":           meta.get("installs"),
        "free":               meta.get("free"),
        "containsAds":        meta.get("containsAds"),
        "offersIAP":          meta.get("offersIAP"),
        "overallScore":       round(overall, 2) if overall else None,
        "recentAvg":          recent_avg,
        "recentCount":        recent.get("count"),
        "sampleSize":         sample_size,
        "latestVersionAvg":   latest_avg,
        "latestVersionCount": recent.get("latestVersionCount"),
        "latestVersion":      recent.get("latestVersion"),
        "deltaRecent":        delta_recent,
        "deltaLatest":        delta_latest,
        "totalRatings":       meta.get("ratings"),
        "histogram": {
            "1": histogram[0], "2": histogram[1], "3": histogram[2],
            "4": histogram[3], "5": histogram[4],
        },
        "recentDist":         recent.get("distribution"),
        "url":                f"https://play.google.com/store/apps/details?id={app_id}",
    }

_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/124.0 Safari/537.36",
    "Accept-Language": "en-US,en;q=0.9",
}


def _icon_key(url):
    return url.split("=")[0] if url else None


def _html_ids(q: str) -> list:
    r = requests.get(
        "https://play.google.com/store/search",
        params={"q": q, "c": "apps", "hl": "en", "gl": "us"},
        headers=_HEADERS,
        timeout=15,
    )
    r.raise_for_status()
    ids = re.findall(r"/store/apps/details\?id=([A-Za-z0-9._]+)", r.text)
    return list(dict.fromkeys(ids))


def _recover_ids(results_raw: list, q: str) -> list:
    broken = [r for r in results_raw if not r.get("appId")]
    if not broken:
        return results_raw

    try:
        html_ids = _html_ids(q)
    except Exception as e:
        log.warning("HTML ID fetch failed for %r: %s", q, e)
        return results_raw

    known = {r["appId"] for r in results_raw if r.get("appId")}
    candidates = [i for i in html_ids if i not in known]

    for r in broken:
        key = _icon_key(r.get("icon"))
        for cid in candidates[:5]:
            try:
                meta = gplay_app(cid, lang="en", country="us")
            except Exception:
                continue
            if _icon_key(meta.get("icon")) == key or meta.get("title") == r.get("title"):
                r["appId"] = cid
                candidates.remove(cid)
                log.info("Recovered %s -> %s", r.get("title"), cid)
                break
    return results_raw


# ── Routes ─────────────────────────────────────────────────────────────────────

@flask_app.route("/")
def index():
    return render_template("index.html")


@flask_app.route("/api/search")
@limiter.limit("20 per minute; 100 per hour")
@global_limiter
def api_search():
    raw_q = request.args.get("q", "")
    try:
        q = _sanitise_query(raw_q)
    except ValueError as e:
        return jsonify({"error": str(e)}), 400

    n = _sanitise_int(request.args.get("n", 10), default=10, min_val=1, max_val=20)

    cache_key = f"search:{q}:{n}"
    cached = _cache_get(cache_key)
    if cached:
        return jsonify(cached)

    try:
        results_raw = search(q, n_hits=n, lang="en", country="us")
        results_raw = _recover_ids(results_raw, q)
    except Exception as e:
        log.error("Search failed: %s", e)
        return jsonify({"error": "Play Store search failed. Check your internet connection."}), 502

    apps = [{
        "appId":     r.get("appId"),
        "title":     r.get("title"),
        "developer": r.get("developer"),
        "icon":      r.get("icon"),
        "score":     round(r["score"], 2) if r.get("score") else None,
        "installs":  r.get("installs"),
        "free":      r.get("free"),
    } for r in results_raw if r.get("appId")]

    data = {"results": apps, "query": q}
    _cache_set(cache_key, data)
    return jsonify(data)


@flask_app.route("/api/analyse/<path:app_id>")
@limiter.limit("60 per minute; 150 per hour")
@global_limiter
def api_analyse(app_id: str):
    try:
        safe_id = _sanitise_app_id(app_id)
    except ValueError as e:
        return jsonify({"error": str(e)}), 400

    raw_sample = request.args.get("sample", 200)
    sample_size = _sanitise_int(raw_sample, default=200, min_val=50, max_val=200)
    # Snap to only valid values: 50 or 200
    sample_size = 50 if sample_size <= 50 else 200

    cache_key = f"analyse:{safe_id}:{sample_size}"
    cached = _cache_get(cache_key)
    if cached:
        log.info("Cache hit: %s", cache_key)
        return jsonify(cached)

    try:
        meta = gplay_app(safe_id, lang="en", country="us")
    except Exception as e:
        log.error("App fetch failed for %s: %s", safe_id, e)
        return jsonify({"error": f"App not found: {safe_id}"}), 404

    try:
        recent = _fetch_recent(safe_id, count=sample_size)
    except Exception as e:
        log.error("Reviews fetch failed for %s: %s", safe_id, e)
        recent = {"avg": None, "count": 0, "latestVersion": None, "distribution": {}}

    result = _build_result(safe_id, meta, recent, sample_size)
    _cache_set(cache_key, result)
    return jsonify(result)


@flask_app.errorhandler(429)
def rate_limited(e):
    return jsonify({"error": "Too many requests. Slow down."}), 429


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    flask_app.run(debug=False, host="0.0.0.0", port=port)
