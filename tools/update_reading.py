#!/usr/bin/env python3
"""WeRead: list candidates privately, select books explicitly, refresh annual totals separately."""
import argparse
import datetime
import json
import os
import pathlib
import re
import sys
import tempfile
import urllib.parse
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
API = "https://i.weread.qq.com/api/agent/gateway"
SKILL_VERSION = "1.0.7"
HOME_COUNT = 4
NOTE_FIELDS = ("recommendation", "review")
BEIJING = datetime.timezone(datetime.timedelta(hours=8))
SKIP_CATEGORIES = ("教育学习", "童书", "少儿", "儿童", "幼儿", "绘本")


class ReadingError(Exception):
    pass


class IncompleteAnnualStats(ReadingError):
    """The annual request succeeded but lacks usable totals."""


def local_key_path():
    return ROOT / "tools/.weread-key.dpapi"


def windows_key(data, *, encrypt):
    import ctypes
    from ctypes import wintypes

    class Blob(ctypes.Structure):
        _fields_ = [("size", wintypes.DWORD), ("data", ctypes.c_void_p)]

    source = ctypes.create_string_buffer(data)
    incoming = Blob(len(data), ctypes.addressof(source))
    outgoing = Blob()
    crypt = ctypes.windll.crypt32
    transform = crypt.CryptProtectData if encrypt else crypt.CryptUnprotectData
    if not transform(ctypes.byref(incoming), None, None, None, None, 1, ctypes.byref(outgoing)):
        raise ReadingError("本机密钥无法加解密，请用当前 Windows 用户重新配置。")
    try:
        return ctypes.string_at(outgoing.data, outgoing.size)
    finally:
        ctypes.windll.kernel32.LocalFree(ctypes.c_void_p(outgoing.data))


def configure_key(key):
    if sys.platform != "win32" or not key.startswith("wrk-") or not key.isascii() or not key.isprintable() or " " in key:
        raise ReadingError("请在 Windows 上输入有效的微信读书 API Key。")
    encrypted = windows_key(key.encode(), encrypt=True)
    if windows_key(encrypted, encrypt=False) != key.encode():
        raise ReadingError("本机密钥校验失败。")
    local_key_path().write_bytes(encrypted)


def api_key():
    key = os.getenv("WEREAD_API_KEY", "").strip()
    if key or sys.platform != "win32" or not local_key_path().is_file():
        return key
    return windows_key(local_key_path().read_bytes(), encrypt=False).decode()


def call(key, api_name, **params):
    if not key:
        raise ReadingError("未设置 WEREAD_API_KEY。可运行 python tools/reading_picker.pyw 在本机输入。")
    body = json.dumps({"api_name": api_name, "skill_version": SKILL_VERSION, **params}).encode()
    request = urllib.request.Request(API, data=body, headers={"Content-Type": "application/json"})
    request.add_unredirected_header("Authorization", "Bearer " + key)
    try:
        with urllib.request.urlopen(request, timeout=25) as response:
            data = json.load(response)
    except (OSError, ValueError) as error:
        raise ReadingError(f"{api_name} 请求失败，请检查网络和微信读书授权。") from error
    if not isinstance(data, dict) or data.get("errcode") not in (None, 0, "0"):
        raise ReadingError(f"微信读书未能返回 {api_name} 数据，请检查授权。")
    return data


def nonnegative_int(value):
    return int(value) if re.fullmatch(r"[0-9]{1,12}", str(value)) else None


def duration(value):
    if value is None:
        return "—"
    if 0 < value < 60:
        return "不足 1 分钟"
    hours, minutes = divmod(value // 60, 60)
    return (f"{hours} 小时 " if hours else "") + f"{minutes} 分钟"


def book_time(key, book_id):
    result = call(key, "/book/readinfo", bookId=book_id)
    total = nonnegative_int(result.get("readingTime"))
    if total is None:
        total = nonnegative_int((result.get("readDetail") or {}).get("totalReadingTime"))
    return total


def book_details(key, book_id):
    details = {}
    total = book_time(key, book_id)
    if total is not None:
        details["reading_time"] = duration(total)
    reviews = call(key, "/review/list", bookId=book_id, count=1)
    score = nonnegative_int(reviews.get("deepVRecommendValue"))
    count = nonnegative_int(reviews.get("deepVUniqueCount"))
    if count and score is not None and score <= 1000:
        details.update(recommend_percent=f"{score / 10:.1f}%", reviewers=count)
    return details


def annual(key):
    data = call(key, "/readdata/detail", mode="annually")
    today = datetime.datetime.now(BEIJING).date()
    total = nonnegative_int(data.get("totalReadTime"))
    counts = {item["stat"]: item.get("counts", "") for item in data.get("readStat") or []
              if isinstance(item, dict) and "stat" in item}
    if total is None or not all(re.fullmatch(r"\d+\s*本", str(counts.get(stat))) for stat in ("读过", "读完")):
        raise IncompleteAnnualStats("年度统计不完整，已保留原数据。")
    days = counts.get("阅读", "")
    stats = {"updated": today.isoformat(), "year": today.year,
             "read": counts["读过"], "finished": counts["读完"],
             "days": days if re.fullmatch(r"\d+\s*天", str(days)) else "",
             "hours": round(total / 3600)}
    return stats, data.get("readLongest") or []


def shelf(key):
    books = call(key, "/shelf/sync").get("books")
    if not isinstance(books, list):
        raise ReadingError("未收到书架列表，请检查授权。")
    eligible = {}
    for book in books:
        book_id = str(book.get("bookId", ""))
        category = str(book.get("category") or "").strip()
        if (book.get("secret") not in (0, "0") or not category or
                any(word in category for word in SKIP_CATEGORIES) or not book.get("title") or
                not re.fullmatch(r"[0-9]{1,20}", book_id)):
            continue
        eligible[book_id] = book
    return eligible


def candidates(key):
    books = shelf(key)
    stats, longest = annual(key)
    ranking = {str(entry["book"]["bookId"]): nonnegative_int(entry.get("readTime"))
               for entry in longest if (entry.get("book") or {}).get("bookId")}
    rows = []
    for book_id, book in books.items():
        stamp = nonnegative_int(book.get("readUpdateTime"))
        rows.append({"id": book_id, "title": book["title"], "author": book.get("author") or "",
                     "annual": ranking.get(book_id), "finished": str(book.get("finishReading")) == "1",
                     "last_read": datetime.datetime.fromtimestamp(stamp, BEIJING).date().isoformat() if stamp else ""})
    rows.sort(key=lambda row: (row["annual"] or 0, row["last_read"]), reverse=True)
    return stats, rows


def recent_candidates(key, *, days, min_minutes, limit, ignore_days):
    """只读提名：近 N 天读过 且（读完 或累计约 ≥M 分钟）；忽略冷却期内不重复提名。"""
    books = shelf(key)
    skip = {identity(book) for book in snapshot()["current"]}
    ledger = ROOT / "_data/reading-suggestions.json"
    ignored = {}
    if ledger.is_file():
        try:
            ignored = json.loads(ledger.read_text(encoding="utf-8")).get("ignored") or {}
        except (OSError, ValueError):
            ignored = {}
    now = datetime.datetime.now(BEIJING)
    cutoff = now.timestamp() - days * 86400
    rows, warnings, recent = [], [], 0
    for book_id, book in books.items():
        if book_id in skip:
            continue
        stamp = nonnegative_int(book.get("readUpdateTime"))
        if not stamp or stamp < cutoff:
            continue
        seen = ignored.get(book_id)
        if seen:
            try:
                base = datetime.datetime.fromisoformat(str(seen)).replace(tzinfo=BEIJING).timestamp()
                if now.timestamp() - base < ignore_days * 86400:
                    continue
            except ValueError:
                pass
        recent += 1
        try:
            state = call(key, "/book/getprogress", bookId=book_id).get("book") or {}
        except ReadingError:
            warnings.append(book_id)
            continue
        finished = nonnegative_int(state.get("progress")) == 100 and bool(state.get("finishTime"))
        seconds = nonnegative_int(state.get("readingTime"))
        if seconds is None:
            seconds = nonnegative_int(state.get("recordReadingTime"))
        if not finished and (seconds is None or seconds < min_minutes * 60):
            continue
        rows.append({"id": book_id, "title": book["title"], "author": book.get("author") or "",
                     "minutes": (seconds // 60) if seconds is not None else None,
                     "finished": finished,
                     "last_read": datetime.datetime.fromtimestamp(stamp, BEIJING).date().isoformat(),
                     "stamp": stamp})
    rows.sort(key=lambda row: row["stamp"], reverse=True)
    qualifying = len(rows)
    for row in rows:
        row.pop("stamp")
    return {"v": 1, "ok": True, "action": "suggest", "window_days": days, "min_minutes": min_minutes,
            "recent_checked": recent, "qualifying": qualifying, "warnings": warnings,
            "candidates": rows[:limit]}


def snapshot():
    return json.loads((ROOT / "_data/reading.json").read_text(encoding="utf-8"))


def save(data):
    target = ROOT / "_data/reading.json"
    with tempfile.TemporaryDirectory(dir=target.parent) as folder:
        temp = pathlib.Path(folder) / target.name
        temp.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        temp.replace(target)


def refresh(key):
    data = snapshot()
    stats, _ = annual(key)
    data.update(stats)
    save(data)
    return stats


def download_cover(url):
    parsed = urllib.parse.urlsplit(url)
    host = parsed.hostname or ""
    if parsed.scheme != "https" or not host.endswith((".weread.qq.com", ".image.myqcloud.com", ".qpic.cn")):
        raise ReadingError("缺少可用的微信读书封面，未更换书架。")
    for source in dict.fromkeys((url.replace("/t6_", "/t7_"), url)):
        try:
            with urllib.request.urlopen(source, timeout=15) as response:
                payload = response.read(5 * 1024 * 1024 + 1)
            if len(payload) <= 5 * 1024 * 1024 and payload.startswith(b"\xff\xd8\xff"):
                return payload
        except OSError:
            continue
    raise ReadingError("封面下载失败或不是 JPEG，未更换书架。")


def identity(book):
    return book.get("id") or pathlib.Path(book["cover"]).stem


def saved_annual(data):
    """Only reuse public totals, keeping the original year and as-of date together."""
    try:
        updated = datetime.date.fromisoformat(data["updated"])
    except (KeyError, TypeError, ValueError):
        return None
    if (updated.isoformat() != data["updated"] or updated > datetime.datetime.now(BEIJING).date()
            or type(data.get("year")) is not int or data["year"] != updated.year
            or type(data.get("hours")) is not int or data["hours"] < 0
            or not all(re.fullmatch(r"\d+\s*本", str(data.get(k))) for k in ("read", "finished"))
            or not re.fullmatch(r"(?:\d+\s*天)?", str(data.get("days")))):
        return None
    return {k: data[k] for k in ("year", "updated", "read", "finished", "days", "hours")}


def select(key, ids, *, notes=None, sync=False, allow_saved_annual=False):
    if not ids or len(set(ids)) != len(ids):
        raise ReadingError("请至少选择一本书，不要重复选择。")
    original = snapshot()
    previous = {identity(book): book for book in original["current"]}
    books = shelf(key)
    if not all(book_id in books for book_id in ids):
        raise ReadingError("所选书籍已不在可展示列表，请重新获取书架。")
    try:
        stats, _ = annual(key)
    except IncompleteAnnualStats:
        if not (sync and allow_saved_annual) or ids != [identity(book) for book in original["current"]]:
            raise
        stats = saved_annual(original)
        if stats is None:
            raise
        print(f"警告：年度统计不完整，沿用截至 {stats['updated']} 的统计。", file=sys.stderr)
    selected, covers = [], {}
    for book_id in ids:
        book = books[book_id]
        prior = previous.get(book_id, {})
        path = f"assets/reading/{book_id}.jpg"
        if not (ROOT / path).is_file():
            covers[path] = download_cover(book.get("cover") or "")
        link = book.get("deepLink") or ""
        entry = {"id": book_id, "title": book["title"], "author": book.get("author") or "", "cover": "/" + path,
                 "link": link if link.startswith("https://weread.qq.com/") else None,
                 "finished": str(book.get("finishReading")) == "1"}
        if sync or not prior.get("id"):
            entry.update(book_details(key, book_id))
        else:
            for field in ("reading_time", "recommend_percent", "reviewers"):
                if field in prior:
                    entry[field] = prior[field]
        if prior.get("reader_summary"):
            entry["reader_summary"] = prior["reader_summary"]
        edits = (notes or {}).get(book_id, prior)
        for field in NOTE_FIELDS:
            text = edits.get(field, "").strip()
            if text:
                entry[field] = text
        selected.append(entry)
    if snapshot() != original:
        raise ReadingError("书架已被其他窗口修改，请重新加载后再保存。")
    for path, payload in covers.items():
        (ROOT / path).parent.mkdir(parents=True, exist_ok=True)
        (ROOT / path).write_bytes(payload)
    save({**stats, "current": selected})
    return stats


def summary(stats):
    return f"{stats['year']} 年 · 读过 {stats['read']} · 读完 {stats['finished']} · 约 {stats['hours']} 小时"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action")
    commands.add_parser("configure", help="在当前 Windows 用户下加密保存本机密钥")
    commands.add_parser("stats", help="仅刷新年度统计（默认），不换书")
    commands.add_parser("sync", help="刷新已选书的累计时长、读完状态、微信读书推荐率和年度统计")
    listing = commands.add_parser("list", help="只读列出候选，优先按今年阅读时长排序")
    listing.add_argument("--limit", type=int, default=12, help="0 表示全部")
    listing.add_argument("--query", default="", help="书名或作者")
    commands.add_parser("select", help="按 ID 顺序保存精选书架").add_argument("ids", nargs="+")
    suggesting = commands.add_parser("suggest", help="只读提名：近 N 天读过且（读完或累计约 ≥M 分钟）")
    suggesting.add_argument("--days", type=int, default=30, help="最近阅读窗口（天）")
    suggesting.add_argument("--min-minutes", type=int, default=15, help="累计时长下限（分钟）")
    suggesting.add_argument("--limit", type=int, default=5, help="最多输出条数")
    suggesting.add_argument("--ignore-days", type=int, default=30, help="忽略后的冷却期（天）")
    args = parser.parse_args()
    if args.action == "configure":
        import getpass
        if not sys.stdin.isatty():
            raise ReadingError("请在交互式终端运行 configure。")
        configure_key(getpass.getpass("微信读书 API Key: ").strip())
        print("已加密保存到本机。")
        return
    key = api_key()
    if args.action == "list":
        stats, rows = candidates(key)
        print(summary(stats))
        print("ID\t书名\t作者\t本年时长（仅年榜）\t最近阅读\t状态")
        matches = [row for row in rows if args.query.casefold() in (row["title"] + row["author"]).casefold()]
        for row in matches[:args.limit or None]:
            print(row["id"], row["title"], row["author"], duration(row["annual"]), row["last_read"] or "—",
                  "读完" if row["finished"] else "—", sep="\t")
    elif args.action == "suggest":
        print(json.dumps(recent_candidates(key, days=args.days, min_minutes=args.min_minutes,
                                           limit=args.limit, ignore_days=args.ignore_days),
                         ensure_ascii=False))
    elif args.action == "select":
        print(summary(select(key, args.ids)), "已保存到本地，未发布。")
    elif args.action == "sync":
        ids = [identity(book) for book in snapshot()["current"]]
        print(summary(select(key, ids, sync=True, allow_saved_annual=True)), f"已同步 {len(ids)} 本书。")
    else:
        print(summary(refresh(key)), "书架未变。")


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    try:
        main()
    except (ReadingError, ValueError, OSError) as error:
        sys.exit(str(error))
