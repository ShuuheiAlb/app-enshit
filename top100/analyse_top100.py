import json
from concurrent.futures import ThreadPoolExecutor
from google_play_scraper import Sort, reviews

SAMPLE = 40

def analyse(app):
    try:
        result, _ = reviews(app["appId"], lang="en", country="au",
                            sort=Sort.NEWEST, count=SAMPLE)
        scores = [r["score"] for r in result if r.get("score")]
        if not scores or not app.get("score"):
            return None
        recent = round(sum(scores) / len(scores), 2)
        return {
            "appId": app["appId"],
            "title": app["title"],
            "overall": round(app["score"], 2),
            "recent": recent,
            "delta": round(recent - app["score"], 2),
        }
    except Exception as e:
        print("failed:", app["appId"], e)
        return None

apps = json.load(open("top100.json"))
with ThreadPoolExecutor(max_workers=5) as ex:
    rows = [r for r in ex.map(analyse, apps) if r]

rows.sort(key=lambda r: r["delta"], reverse=True)  # best to worst
json.dump(rows, open("au_top100_ranked.json", "w"), indent=2)