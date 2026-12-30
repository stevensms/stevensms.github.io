#!/usr/bin/env python3
"""书架提名与审批：每周生成提名 Issue，解析仓库主的批准回复并更新书架（只改文件，不做 git 操作）。

  python3 tools/reading_review.py propose [--days 30] [--min-minutes 15] [--limit 5] [--dry-run]
  python3 tools/reading_review.py comment --issue N --author LOGIN   # 回复正文从标准输入读
  python3 tools/reading_review.py close   --issue N

- propose：用 update_reading 的提名口径算候选，过滤掉未处理的旧 Issue 后新建本期提名 Issue；
- comment：校验仅仓库主本人有效，解析「加 N / 忽略 N / 全部加 / 都不要」指令，
  调用 select 更新书架，编辑 Issue 正文（✅/⏭️），处理完自动关闭；
- close：Issue 被关闭时，把仍未处理的条目记为忽略（四周内不再提名）。
退出码：0 成功（即使无事可做）· 1 出错。输出为一行 JSON。
"""
import argparse
import datetime
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import update_reading as ur

OWNER = os.getenv("READING_REVIEW_OWNER", "stevensms")
LABEL = "bookshelf-suggestion"
BEIJING = datetime.timezone(datetime.timedelta(hours=8))
LINE = re.compile(r"^(\d+)\.\s.*?<!--\s*book:(\d+)\s*-->")
TITLE = re.compile(r"《(.*?)》")
RESOLVED = ("✅", "⏭️")
LEDGER = ROOT / "_data/reading-suggestions.json"
HINT = "没看懂这条指令。请回复：`加 1 3` / `忽略 2` / `全部加` / `都不要`。"


class ReviewError(ur.ReadingError):
    pass


def gh(*args, check=True):
    result = subprocess.run(["gh", *args], capture_output=True, text=True)
    if check and result.returncode != 0:
        raise ReviewError("gh %s 失败：%s" % (" ".join(args[:2]), (result.stderr or result.stdout).strip()[:300]))
    return result.stdout


def gh_json(*args):
    return json.loads(gh(*args) or "[]")


def ensure_label():
    names = [item.get("name") for item in gh_json("label", "list", "--json", "name", "--limit", "100")]
    if LABEL not in names:
        gh("label", "create", LABEL, "--color", "0e8a16", "--description", "每周书架提名与批准")


def line_rows(body):
    rows = []
    for raw in (body or "").splitlines():
        m = LINE.match(raw.strip())
        if m:
            t = TITLE.search(raw)
            rows.append({"n": int(m.group(1)), "id": m.group(2), "raw": raw,
                         "title": t.group(1) if t else "",
                         "resolved": any(x in raw for x in RESOLVED)})
    return rows


def open_issues():
    try:
        return gh_json("issue", "list", "--label", LABEL, "--state", "open", "--limit", "50", "--json", "number,body")
    except (ReviewError, OSError):
        return []


def rewrite(body, mapping):
    lines = []
    for raw in (body or "").splitlines():
        m = LINE.match(raw.strip())
        if m and int(m.group(1)) in mapping:
            t = TITLE.search(raw)
            lines.append("%s. %s《%s》 <!-- book:%s -->" % (m.group(1), mapping[int(m.group(1))],
                                                           t.group(1) if t else "", m.group(2)))
        else:
            lines.append(raw)
    return "\n".join(lines)


def edit_issue(number, body):
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".md", delete=False) as handle:
        handle.write(body)
        name = handle.name
    try:
        gh("issue", "edit", str(number), "--body-file", name)
    finally:
        try:
            os.unlink(name)
        except OSError:
            pass


def mark_ignored(ids):
    data = {}
    if LEDGER.is_file():
        try:
            data = json.loads(LEDGER.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
    today = datetime.datetime.now(BEIJING).date().isoformat()
    cutoff = (datetime.datetime.now(BEIJING) - datetime.timedelta(days=180)).date().isoformat()
    ignored = {k: v for k, v in (data.get("ignored") or {}).items() if str(v) >= cutoff}
    for book_id in ids:
        ignored[book_id] = today
    LEDGER.write_text(json.dumps({"v": 1, "updated": today, "ignored": ignored}, ensure_ascii=False, indent=1) + "\n",
                      encoding="utf-8")


NUMERALS = {"一": "1", "二": "2", "三": "3", "四": "4", "五": "5", "六": "6", "七": "7", "八": "8", "九": "9", "十": "10"}


def parse_command(text, count):
    """识别：加 N 3 / 忽略 N / 全部加 / 都不要 / 纯序号；「第X本」的中文数字也会认。歧义返回 None。"""
    t = re.sub(r"第([一二三四五六七八九十]{1,2})", lambda m: "第" + NUMERALS.get(m.group(1), m.group(1)),
               (text or "").strip())
    if not t or len(t) > 300:
        return None
    nums = sorted({int(n) for n in re.findall(r"\d{1,2}", t)})
    valid = [n for n in nums if 1 <= n <= count]
    every = bool(re.search(r"全部|所有|都|全|均", t))
    if re.search(r"忽略|不要|不用|拒绝|跳过", t):
        if valid:
            return {"ignore": valid}
        if every:
            return {"ignore": list(range(1, count + 1))}
        return None
    add = bool(re.search(r"加|批准|纳入|通过|要", t))
    if add and valid:
        return {"approve": valid}
    if add and every and not nums:
        return {"approve": list(range(1, count + 1))}
    if valid and re.fullmatch(r"[\d\s,，、+]+", t):
        return {"approve": valid}
    return None


def describe(candidate, days):
    if candidate.get("finished"):
        extra = "已读完"
    elif candidate.get("minutes") is None:
        extra = "刚读过"
    elif candidate["minutes"] < 1:
        extra = "不足 1 分钟"
    else:
        extra = "%d 分钟" % candidate["minutes"]
    return "《%s》 — %s · 近 %d 天读过 · %s" % (candidate["title"], candidate.get("author") or "佚名", days, extra)


def propose(args):
    if not args.dry_run:
        ensure_label()
    result = ur.recent_candidates(ur.api_key(), days=args.days, min_minutes=args.min_minutes,
                                  limit=args.limit, ignore_days=args.ignore_days)
    pending = set()
    for issue in open_issues():
        for row in line_rows(issue.get("body")):
            if not row["resolved"]:
                pending.add(row["id"])
    fresh = [c for c in result["candidates"] if c["id"] not in pending]
    out = {"v": 1, "ok": True, "action": "propose", "window_days": args.days, "min_minutes": args.min_minutes,
           "recent_checked": result["recent_checked"], "qualifying": result["qualifying"],
           "pending_in_issues": len(pending), "new": len(fresh), "created": False}
    if not fresh:
        out["reason"] = "没有新的候选"
    else:
        lines = ["每周书架提名：以下书籍符合入选口径「近 %d 天读完，或近 %d 天读过且累计 ≥%d 分钟」，请批准。"
                 % (args.days, args.days, args.min_minutes), ""]
        for i, candidate in enumerate(fresh, 1):
            lines.append("%d. %s <!-- book:%s -->" % (i, describe(candidate, args.days), candidate["id"]))
        lines += ["", "回复方式（仅仓库主本人回复生效）：",
                  "- `加 1 3` 加入书架，或 `全部加`；",
                  "- `忽略 2` 四周内不再提名，或 `都不要`。"]
        body = "\n".join(lines)
        if args.dry_run:
            out["dry_run"] = True
            out["issue_body"] = body
        else:
            title = "书架提名 %s（%d 本）" % (datetime.datetime.now(BEIJING).date().isoformat(), len(fresh))
            out["created"] = True
            out["issue"] = gh("issue", "create", "--title", title, "--label", LABEL, "--body", body).strip()
    print(json.dumps(out, ensure_ascii=False))


def comment(args):
    out = {"v": 1, "ok": True, "action": "comment", "issue": args.issue, "changed": False}
    if args.author != OWNER:
        out.update(ok=False, reason="非仓库主的回复，已忽略")
        print(json.dumps(out, ensure_ascii=False))
        return
    issue = json.loads(gh("issue", "view", str(args.issue), "--json", "body,state"))
    if issue.get("state") != "OPEN":
        out.update(ok=False, reason="Issue 不是开启状态")
        print(json.dumps(out, ensure_ascii=False))
        return
    rows = line_rows(issue.get("body"))
    open_rows = [r for r in rows if not r["resolved"]]
    if not open_rows:
        print(json.dumps(out, ensure_ascii=False))
        return
    cmd = parse_command(args.text, max(r["n"] for r in rows))
    if cmd is None:
        gh("issue", "comment", str(args.issue), "--body", HINT)
        out["hint"] = True
        print(json.dumps(out, ensure_ascii=False))
        return
    by_n = {r["n"]: r for r in rows}
    approve = [by_n[n] for n in cmd.get("approve", []) if n in by_n and not by_n[n]["resolved"]]
    ignore = [by_n[n] for n in cmd.get("ignore", []) if n in by_n and not by_n[n]["resolved"]]
    if not approve and not ignore:
        gh("issue", "comment", str(args.issue), "--body", "这些条目已经处理过了。")
        print(json.dumps(out, ensure_ascii=False))
        return
    mapping = {}
    try:
        if approve:
            current = [ur.identity(book) for book in ur.snapshot()["current"]]
            ids = current + [r["id"] for r in approve if r["id"] not in current]
            ur.select(ur.api_key(), ids)
            mapping.update({r["n"]: "✅ 已加入" for r in approve})
        if ignore:
            mark_ignored([r["id"] for r in ignore])
            mapping.update({r["n"]: "⏭️ 已忽略" for r in ignore})
    except (ur.ReadingError, ValueError, OSError) as error:
        gh("issue", "comment", str(args.issue), "--body", "执行失败：%s" % str(error)[:200])
        raise
    edit_issue(args.issue, rewrite(issue["body"], mapping))
    remaining = [r for r in open_rows if r["n"] not in mapping]
    if not remaining:
        gh("issue", "close", str(args.issue), "--comment", "本轮候选已全部处理。")
    else:
        gh("issue", "comment", str(args.issue), "--body",
           "已加入 %d 本，已忽略 %d 本；剩余 %d 条待处理。" % (len(approve), len(ignore), len(remaining)))
    out.update(changed=True, approved=[r["id"] for r in approve], ignored=[r["id"] for r in ignore],
               remaining=len(remaining))
    print(json.dumps(out, ensure_ascii=False))


def close(args):
    out = {"v": 1, "ok": True, "action": "close", "issue": args.issue, "changed": False}
    issue = json.loads(gh("issue", "view", str(args.issue), "--json", "body,state"))
    rows = line_rows(issue.get("body"))
    open_rows = [r for r in rows if not r["resolved"]]
    if not open_rows:
        print(json.dumps(out, ensure_ascii=False))
        return
    mark_ignored([r["id"] for r in open_rows])
    edit_issue(args.issue, rewrite(issue["body"], {r["n"]: "⏭️ 已忽略（随关闭处理）" for r in open_rows}))
    gh("issue", "comment", str(args.issue), "--body", "未处理的 %d 条已按「忽略」处理，四周内不再提名。" % len(open_rows))
    out.update(changed=True, ignored=[r["id"] for r in open_rows])
    print(json.dumps(out, ensure_ascii=False))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    proposing = commands.add_parser("propose", help="计算提名并创建 Issue")
    proposing.add_argument("--days", type=int, default=30)
    proposing.add_argument("--min-minutes", type=int, default=15)
    proposing.add_argument("--limit", type=int, default=5)
    proposing.add_argument("--ignore-days", type=int, default=30)
    proposing.add_argument("--dry-run", action="store_true")
    commenting = commands.add_parser("comment", help="处理一条批准回复")
    commenting.add_argument("--issue", type=int, required=True)
    commenting.add_argument("--author", default="")
    closing = commands.add_parser("close", help="关闭 Issue 时处理未决条目")
    closing.add_argument("--issue", type=int, required=True)
    args = parser.parse_args()
    if args.action == "propose":
        propose(args)
    elif args.action == "comment":
        args.text = sys.stdin.read()
        comment(args)
    else:
        close(args)


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    try:
        main()
    except (ur.ReadingError, ValueError, OSError) as error:
        print(json.dumps({"v": 1, "ok": False, "error": str(error)[:300]}, ensure_ascii=False), file=sys.stderr)
        sys.exit(1)
