#!/usr/bin/env python3
"""Refresh _data/reading.json from WeRead (public books only).

Usage:  WEREAD_API_KEY=wrk-... python3 tools/update_reading.py
Writes _data/reading.json and downloads covers to assets/reading/.
Private (secret) books and children's/learning categories are never published.
"""
import json, os, pathlib, time, urllib.request, datetime

ROOT = pathlib.Path(__file__).resolve().parent.parent
API = "https://i.weread.qq.com/api/agent/gateway"
SKILL_VERSION = "1.0.7"
SHOW = 4                      # how many "最近在读" books to show
SKIP_CATEGORY_PREFIX = ("教育学习", "童书", "少儿")


def call(api_name, **kw):
    body = json.dumps({"api_name": api_name, "skill_version": SKILL_VERSION, **kw}).encode()
    req = urllib.request.Request(API, data=body, headers={
        "Authorization": "Bearer " + os.environ["WEREAD_API_KEY"], "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        d = json.load(r)
    if d.get("errcode"):
        raise SystemExit(f"{api_name}: errcode {d['errcode']} {d.get('errmsg')}")
    return d


def main():
    shelf = call("/shelf/sync")
    books = [b for b in shelf.get("books", [])
             if str(b.get("secret", "0")) != "1"
             and not str(b.get("category") or "").startswith(SKIP_CATEGORY_PREFIX)
             and b.get("readUpdateTime")]
    books.sort(key=lambda b: -int(b["readUpdateTime"]))

    cover_dir = ROOT / "assets/reading"
    cover_dir.mkdir(parents=True, exist_ok=True)
    current = []
    for b in books[:SHOW]:
        local = f"assets/reading/{b['bookId']}.jpg"
        if not (ROOT / local).exists() and b.get("cover"):
            # t6_ = small cover; t7_ is larger. Use t7 for crisp 2x display.
            url = b["cover"].replace("/t6_", "/t7_")
            try:
                urllib.request.urlretrieve(url, ROOT / local)
            except Exception:
                urllib.request.urlretrieve(b["cover"], ROOT / local)
        current.append({
            "title": b["title"], "author": b.get("author") or "",
            "cover": "/" + local, "link": b.get("deepLink") or "",
            "finished": str(b.get("finishReading")) == "1",
            "last_read": datetime.date.fromtimestamp(int(b["readUpdateTime"])).isoformat(),
        })

    year = call("/readdata/detail", mode="annually")
    stat = {s["stat"]: s["counts"] for s in year.get("readStat", [])}
    out = {
        "updated": datetime.date.today().isoformat(),
        "year": datetime.date.today().year,
        "read": stat.get("读过", ""), "finished": stat.get("读完", ""), "days": stat.get("阅读", ""),
        "hours": round(int(year.get("totalReadTime") or 0) / 3600),
        "current": current,
    }
    (ROOT / "_data").mkdir(exist_ok=True)
    (ROOT / "_data/reading.json").write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n")
    print(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
