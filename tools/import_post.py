#!/usr/bin/env python3
"""统一文章导入 CLI：公众号链接 / Markdown 文件 / JSON（文件或 stdin）→ 私有草稿 → 显式发布。

  python tools/import_post.py wechat "https://mp.weixin.qq.com/s/xxxx" [--slug my-slug] [--html-file 另存.html]
  python tools/import_post.py markdown 成稿.md --slug my-slug [--title "标题"] [--wechat "原文链接"]
  python tools/import_post.py json 成稿.json        # 或 json -（从标准输入读 UTF-8）
  python tools/import_post.py publish drafts/2026-12-30-my-slug [--preview]

- 导入只在 drafts/<日期>-<slug>/ 生成私有草稿（Git 忽略、不上线，图片同样私有）；
  publish 才写 _posts/ 和 assets/posts/：只生成文件、不执行 git 操作、不覆盖已有内容。
- 图片只下载 https + 微信 CDN（*.qpic.cn / *.qlogo.cn）；file://、本地路径、http、陌生域名
  一律跳过并记进 warnings，绝不读取本地文件。
- 输出始终是一行 JSON：成功写 stdout，失败写 stderr 且退出码非零。字段与流程见 WRITING.md。
- 退出码：0 成功 · 3 输入不合法 · 4 抓取失败 · 5 冲突（重复或已存在）· 6 文件系统错误（2 为参数用法错误）。
"""
import argparse
import datetime
import hashlib
import html
import json
import pathlib
import re
import shutil
import subprocess
import sys
from html.parser import HTMLParser
from urllib.parse import urlsplit


def configure_stdio():
    # Windows pipes otherwise use the system code page even for a UTF-8 payload.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, 'reconfigure'):
            stream.reconfigure(encoding='utf-8')

ROOT = pathlib.Path(__file__).resolve().parent.parent
BJ = datetime.timezone(datetime.timedelta(hours=8))
UA = ("Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 "
      "(KHTML, like Gecko) Mobile/15E148 MicroMessenger/8.0.47")
EXIT = {"input": 3, "fetch": 4, "conflict": 5, "io": 6}
SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,79}$")
DRAFT_RE = re.compile(r"^(\d{4}-\d{2}-\d{2})-([a-z0-9][a-z0-9-]{0,79})$")
IMAGE_REF = re.compile(r"\]\((?:\./)?images/([^)\s]+)\)")
IMG_EXT = ("jpg", "png", "gif", "webp", "bmp")
BLOCKED = {
    "环境异常": "页面提示「环境异常」，需要验证",
    "请在微信客户端打开": "提示只能在微信客户端内打开",
    "已被发布者删除": "文章已被发布者删除",
    "违规无法查看": "文章因违规被下架",
    "访问过于频繁": "访问过于频繁被限流",
    "参数错误": "链接参数错误",
}
HINT = ("手工方式：1) 浏览器另存网页后用 wechat <链接> --html-file <文件.html>；"
        "2) 正文转 Markdown 后用 markdown <文件.md> --slug <名> --wechat <链接>；"
        "3) 交外部 Agent 准备 JSON 后用 json -（字段见 WRITING.md）")
EX = """示例：
  python tools/import_post.py wechat "https://mp.weixin.qq.com/s/xxxx" --slug my-slug
  python tools/import_post.py markdown 成稿.md --slug my-slug --wechat "https://mp.weixin.qq.com/s/xxxx"
  python tools/import_post.py json -                 # 或 json 成稿.json
  python tools/import_post.py publish drafts/2026-12-30-my-slug --preview
"""


class Fail(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code, self.message = code, message


def now_bj():
    return datetime.datetime.now(BJ)


def fmt_date(dt):
    return dt.strftime("%Y-%m-%d %H:%M:%S +0800")


def rel(root, p):
    return pathlib.Path(p).resolve().relative_to(pathlib.Path(root).resolve()).as_posix()


def check_slug(text):
    slug = (text or "").strip().lower()
    if not SLUG_RE.match(slug):
        raise Fail("input", "slug 不合法：%r（只允许小写字母、数字和连字符）" % text)
    return slug


def check_url(text):
    text = (text or "").strip()
    if not re.match(r"^https?://", text):
        raise Fail("input", "链接必须以 http(s):// 开头：%s" % text)
    return text


def norm_tags(value):
    if value in (None, ""):
        return []
    if isinstance(value, str):
        value = re.split(r"[,，]", value)
    if not isinstance(value, list) or any(not isinstance(t, str) or not t.strip() for t in value):
        raise Fail("input", "tags 必须是字符串数组或逗号分隔字符串")
    return [t.strip() for t in value]


def make_summary(lines, limit=70):
    plain = re.sub(r"[*>#\-!\[\]()]", "", " ".join(l for l in lines if not l.startswith("![")))
    plain = re.sub(r"\s+", " ", plain).strip()
    return plain if len(plain) <= limit else plain[:limit].rstrip("，。、；：,;: ") + "…"


def parse_date(text):
    if text is None:
        return now_bj()
    if isinstance(text, str) and re.fullmatch(r'\d{4}-\d{2}-\d{2}(?:[ T]\d\d:\d\d(?::\d\d)?(?: ?(?:Z|[+-]\d\d:?[0-5]\d))?)?', text.strip()):
        try:
            dt = datetime.datetime.fromisoformat(text.strip().replace('Z', '+00:00'))
            return dt.astimezone(BJ) if dt.tzinfo else dt.replace(tzinfo=BJ)
        except (ValueError, OverflowError):
            pass
    raise Fail("input", '日期格式无法识别：%r（可用 2026-12-30 或 "2026-12-30 21:30:00 +0800"）' % text)


def fetch(url, out=None):
    """只抓 https（微信 UA/Referer）。out 给定则写二进制（图片），否则返回 utf-8 文本。"""
    if not url.startswith("https://"):
        raise Fail("fetch", "只允许 https 地址：%s" % url)
    curl = shutil.which("curl")
    if not curl:
        raise Fail("fetch", "找不到 curl 命令，无法抓取：%s" % url)
    cmd = [curl, "-fsS", "--globoff", "--proto", "=https", "--max-time", "60",
           "-A", UA, "-e", "https://mp.weixin.qq.com/", url]
    if out:
        r = subprocess.run(cmd + ["-o", str(out), "-w", "%{http_code} %{content_type}"], capture_output=True)
        if r.returncode or not r.stdout.startswith(b'200 image/') or not out.is_file() or not out.stat().st_size:
            try:
                out.unlink()
            except OSError:
                pass
            raise Fail("fetch", "下载失败（curl %d）：%s" % (r.returncode, url))
        return None
    r = subprocess.run(cmd + ['--location', '--max-redirs', '3', '--proto-redir', '=https'], capture_output=True)
    if r.returncode != 0:
        raise Fail('fetch', '抓取失败（curl %d）；%s' % (r.returncode, HINT))
    return r.stdout.decode("utf-8", "ignore")


def img_url(src):
    """只接受 https + 微信 CDN（*.qpic.cn / *.qlogo.cn）的图片地址，其余一律不取。"""
    try:
        url = urlsplit(src)
    except ValueError:
        return None
    if url.scheme == 'https' and re.fullmatch(r'[a-zA-Z0-9.-]+\.(?:qpic|qlogo)\.cn', url.netloc):
        return src
    return None


def img_ext(src):
    m = re.search(r"[?&]wx_fmt=(\w+)", src)
    ext = (m.group(1) if m else pathlib.PurePosixPath(re.sub(r"[?#].*$", "", src)).suffix.lstrip(".")).lower()
    return "jpg" if ext in ("", "jpeg") or ext not in IMG_EXT else ext


class Grab(HTMLParser):
    """收集指定 id 元素的内部原始 HTML（按标签配对，适合保存下来的整页）。"""

    VOID = {"br", "img", "hr", "meta", "link", "input", "area", "base", "col",
            "source", "track", "wbr", "embed"}

    def __init__(self, wanted):
        super().__init__(convert_charrefs=False)
        self.wanted, self.stack, self.found, self.out = wanted, [], False, []

    def handle_starttag(self, tag, attrs):
        if not self.found:
            if dict(attrs).get("id") == self.wanted:
                self.found, self.stack = True, [tag]
            return
        if not self.stack:
            return
        if tag in self.VOID:
            self.out.append(self.get_starttag_text())
        else:
            self.stack.append(tag)
            self.out.append(self.get_starttag_text())

    def handle_startendtag(self, tag, attrs):
        if self.stack:
            self.out.append(self.get_starttag_text())

    def handle_entityref(self, name):
        self.handle_data('&%s;' % name)

    def handle_charref(self, name):
        self.handle_data('&#%s;' % name)

    def handle_endtag(self, tag):
        if self.found and tag in self.stack:
            while self.stack.pop() != tag:
                pass
            if self.stack:
                self.out.append("</%s>" % tag)

    def handle_data(self, data):
        if self.found and self.stack:
            self.out.append(data)


def parse_wechat_page(page):
    """返回 (标题, 发布时间或 None, 正文 HTML)；抓不到正文时说明原因并提示手工方式。"""
    grab = Grab("js_content")
    try:
        grab.feed(page)
    except Exception:
        pass
    body = "".join(grab.out)
    if not body.strip():
        reason = next((v for k, v in BLOCKED.items() if k in page),
                      "页面里没有找到正文（文章可能被删，或需要在微信里打开）")
        raise Fail("fetch", "抓不到正文：%s；%s" % (reason, HINT))
    m = re.search(r'id="activity-name"[^>]*>(.*?)</h1>', page, re.S)
    title = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", m.group(1)))).strip() if m else ""
    ct = re.search(r'''\b(?:ct|create_time)\s*=\s*['"]?(\d{10})\b''', page)
    return title, (datetime.datetime.fromtimestamp(int(ct.group(1)), BJ) if ct else None), body


class MD(HTMLParser):
    """微信正文 HTML → Markdown 片段（沿用原 tools/wx2md.py 的转换器）。"""

    BLOCK = {"p", "section", "div", "h1", "h2", "h3", "h4", "blockquote", "li", "figure"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out, self.buf, self.stack, self.imgs = [], [], [], []
        self.bold, self.spans, self.href = 0, [], None
        self.img_index = {}

    def flush(self, prefix=""):
        text = "".join(self.buf).replace(" ", " ")
        text = re.sub(r"[ \t]+", " ", text).strip()
        text = re.sub(r"\*\*(\s*)\*\*", r"\1", text)
        text = re.sub(r"\*\*\s+", "**", text) if text.count("**") % 2 == 0 else text.replace("**", "")
        if text and text not in ("**", "****"):
            self.out.append(prefix + text)
        self.buf = []

    def prefix(self):
        for t in reversed(self.stack):
            if t in ("h1", "h2"):
                return "## "
            if t in ("h3", "h4"):
                return "### "
            if t == "blockquote":
                return "> "
            if t == "li":
                return "- "
        return ""

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in self.BLOCK:
            self.flush(self.prefix())
        style = (a.get("style") or "").replace(" ", "")
        if tag in ("strong", "b") or (tag == "span" and re.search(r"font-weight:(bold|[6-9]00)", style)):
            self.bold += 1
            self.spans.append(True)
            self.buf.append("**")
        elif tag == "span":
            self.spans.append(False)
        if tag == "a" and (a.get("href") or "").startswith("http"):
            self.href = a["href"]
            self.buf.append("[")
        elif tag == "br":
            self.flush(self.prefix())
        elif tag == "img":
            src = a.get("data-src") or a.get("src") or ""
            if src:
                self.flush(self.prefix())
                if src not in self.img_index:
                    self.img_index[src] = len(self.imgs)
                    self.imgs.append(src)
                self.out.append("![]({{IMG%d}})" % self.img_index[src])
        if tag in self.BLOCK:
            self.stack.append(tag)

    def handle_endtag(self, tag):
        if tag in ("strong", "b") and self.bold:
            self.bold -= 1
            self.buf.append("**")
        elif tag == "span" and self.spans and self.spans.pop() and self.bold:
            self.bold -= 1
            self.buf.append("**")
        if tag == "a" and self.href:
            self.buf.append("](%s)" % self.href)
            self.href = None
        if tag in self.BLOCK:
            self.flush(self.prefix())
            if tag in self.stack:
                while self.stack.pop() != tag:
                    pass

    def handle_data(self, data):
        self.buf.append(data)


def front_wechat(text):
    m = re.match(r"---\n(.*?)\n---\n", text, re.S)
    w = re.search(r'^wechat:\s*"?(.+?)"?\s*$', m.group(1), re.M) if m else None
    return w.group(1).strip() if w else ""


def check_month(root, date, slug):
    # The public permalink has no day: a different filename can still replace a page.
    for path in (root / '_posts').glob('%s-??-%s.md' % (date[:7], slug)):
        raise Fail('conflict', '路由冲突：%s 已占用 /writing/%s/%s/%s/' %
                   (rel(root, path), date[:4], date[5:7], slug))


def check_conflicts(root, date, slug, wechat_url):
    """同名文章、同月路由、同一链接、已有草稿都不允许重复；本工具从不覆盖已有内容。"""
    d = date.strftime("%Y-%m-%d")
    target = root / "_posts" / ("%s-%s.md" % (d, slug))
    if target.exists():
        raise Fail("conflict", "已有同名文章：%s（本工具不覆盖旧内容）" % rel(root, target))
    check_month(root, d, slug)
    if wechat_url:
        files = list((root / "_posts").glob("*.md")) + list((root / "drafts").glob("*/post.md"))
        for f in files:
            if front_wechat(f.read_text(encoding="utf-8", errors="ignore")) == wechat_url:
                raise Fail("conflict", "链接已导入过：%s" % rel(root, f))
    ddir = root / "drafts" / ("%s-%s" % (d, slug))
    if ddir.exists():
        raise Fail("conflict", "草稿已存在：%s（先手动删除再导入）" % rel(root, ddir))
    if any((root / 'drafts').glob('%s-??-%s/post.md' % (d[:7], slug))):
        raise Fail('conflict', '已有相同月份和 slug 的草稿，请换一个 slug')
    return ddir


def write_post_file(ddir, *, title, date, slug, summary, wechat, tags, body):
    fm = [("title", title), ("date", fmt_date(date)), ("summary", summary)]
    if wechat:
        fm.append(("wechat", wechat))
    if tags:
        fm.append(("tags", tags))
    head = "---\n" + "".join("%s: %s\n" % (k, json.dumps(v, ensure_ascii=False)) for k, v in fm) + "---\n\n"
    (ddir / "post.md").write_text(head + body.strip("\n") + "\n", encoding="utf-8")


def download_images(ddir, srcs, names, warnings):
    """只下载微信 CDN 的 https 图；本地路径等跳过，失败仅告警（发布时会拒绝缺图引用）。"""
    ok = 0
    for i, (src, name) in enumerate(zip(srcs, names), 1):
        if not img_url(src):
            warnings.append("跳过非微信图床图片（不读取本地文件）：%s" % src[:80])
            continue
        try:
            (ddir / "images").mkdir(exist_ok=True)
            fetch(src, ddir / "images" / name)
            ok += 1
        except Fail as e:
            warnings.append("图片 %d 本地化失败：%s" % (i, e.message))
    return ok


def import_result(mode, *, date, slug, title, summary, ddir, root, warnings, images, wechat="", tags=None):
    r = {"v": 1, "ok": True, "action": "import", "mode": mode, "title": title, "slug": slug,
         "date": fmt_date(date), "summary": summary,
         "route": "/writing/%04d/%02d/%s/" % (date.year, date.month, slug),
         "draft_dir": rel(root, ddir), "post_file": rel(root, ddir / "post.md"),
         "images": images, "warnings": warnings}
    if wechat:
        r["wechat"] = wechat
    if tags:
        r["tags"] = tags
    return r


def cmd_wechat(root, args):
    url = html.unescape(args.url.strip())
    if not re.match(r"^https://mp\.weixin\.qq\.com/", url):
        raise Fail("input", "只支持 https://mp.weixin.qq.com/ 的文章链接：%s" % url)
    if args.html_file:
        p = pathlib.Path(args.html_file)
        if not p.is_file():
            raise Fail("input", "找不到 HTML 文件：%s" % args.html_file)
        page = p.read_text(encoding="utf-8-sig", errors="replace")
    else:
        page = fetch(url)
    title, ts, body_html = parse_wechat_page(page)
    if not title:
        raise Fail("input", "页面里找不到标题（可改用 markdown/json 方式自行提供）")
    date = ts or now_bj()
    slug = check_slug(args.slug) if args.slug else hashlib.md5(url.encode("utf-8")).hexdigest()[:8]
    ddir = check_conflicts(root, date, slug, url)
    parser = MD()
    parser.feed(body_html)
    parser.flush()
    lines = [l for l in parser.out if not re.fullmatch(r"\**\s*\**", l)]
    names = ["%d.%s" % (i, img_ext(s)) for i, s in enumerate(parser.imgs, 1)]
    for i, (src, name) in enumerate(zip(parser.imgs, names)):
        lines = [l.replace("{{IMG%d}}" % i, "images/%s" % name if img_url(src) else "") for l in lines]
    lines = [l for l in lines if l.strip() and l != "![]()"]
    if not lines:
        raise Fail("fetch", "正文解析为空；%s" % HINT)
    ddir.mkdir(parents=True)
    warnings = []
    ok = download_images(ddir, parser.imgs, names, warnings)
    summary = make_summary(lines)
    write_post_file(ddir, title=title, date=date, slug=slug, summary=summary, wechat=url, tags=[], body="\n\n".join(lines))
    return import_result("wechat", date=date, slug=slug, title=title, summary=summary, ddir=ddir, root=root,
                         warnings=warnings, images=ok, wechat=url)


def cmd_markdown(root, args):
    p = pathlib.Path(args.file)
    if not p.is_file():
        raise Fail("input", "找不到 Markdown 文件：%s" % args.file)
    try:
        lines = p.read_text(encoding="utf-8-sig").splitlines()
    except UnicodeDecodeError:
        raise Fail("input", "文件不是 UTF-8 编码：%s" % args.file)
    title = (args.title or "").strip()
    for i, line in enumerate(lines):
        m = re.match(r"#\s+(.*\S)\s*$", line)
        if m:
            if not title:
                title = m.group(1)
            del lines[i]
            break
    if not title:
        raise Fail("input", "没有标题：文件里找不到 `# 一级标题`，也没有传 --title")
    if not args.slug:
        raise Fail("input", "markdown 模式必须用 --slug 指定文件名（小写字母/数字/连字符）")
    slug = check_slug(args.slug)
    wechat = check_url(args.wechat) if args.wechat else ""
    body = "\n".join(lines).strip("\n")
    if not body.strip():
        raise Fail("input", "正文是空的：%s" % args.file)
    date, summary = now_bj(), make_summary(body.splitlines())
    ddir = check_conflicts(root, date, slug, wechat)
    ddir.mkdir(parents=True)
    write_post_file(ddir, title=title, date=date, slug=slug, summary=summary, wechat=wechat, tags=[], body=body)
    return import_result("markdown", date=date, slug=slug, title=title, summary=summary, ddir=ddir, root=root,
                         warnings=[], images=0, wechat=wechat)


def cmd_json(root, args):
    if args.src == "-":
        raw = sys.stdin.buffer.read()
    else:
        p = pathlib.Path(args.src)
        if not p.is_file():
            raise Fail("input", "找不到 JSON 文件：%s" % args.src)
        raw = p.read_bytes()
    try:
        data = json.loads(raw.decode("utf-8-sig"))
    except UnicodeDecodeError:
        raise Fail("input", "JSON 必须是 UTF-8 编码")
    except json.JSONDecodeError as e:
        raise Fail("input", "JSON 解析失败：%s" % e)
    schema = "必需 title/slug/body，可选 date/summary/wechat/tags（见 WRITING.md）"
    if not isinstance(data, dict):
        raise Fail("input", "JSON 顶层必须是对象：%s" % schema)
    for key in ("title", "slug", "body"):
        if not isinstance(data.get(key), str) or not data[key].strip():
            raise Fail("input", "缺少必需字段或类型不对：%s（%s）" % (key, schema))
    if data.get("summary") is not None and not isinstance(data["summary"], str):
        raise Fail("input", "summary 必须是字符串")
    if data.get("wechat") is not None and not isinstance(data["wechat"], str):
        raise Fail("input", "wechat 必须是字符串")
    title, slug, body = data["title"].strip(), check_slug(data["slug"]), data["body"].strip("\n")
    date = parse_date(data.get("date"))
    wechat = check_url(data["wechat"]) if data.get("wechat") else ""
    tags = norm_tags(data.get("tags"))
    summary = (data.get("summary") or "").strip() or make_summary(body.splitlines())
    ddir = check_conflicts(root, date, slug, wechat)
    ddir.mkdir(parents=True)
    write_post_file(ddir, title=title, date=date, slug=slug, summary=summary, wechat=wechat, tags=tags, body=body)
    return import_result("json", date=date, slug=slug, title=title, summary=summary, ddir=ddir, root=root,
                         warnings=[], images=0, wechat=wechat, tags=tags)


def find_draft(root, target):
    for c in (root / target, root / "drafts" / target):
        if c.is_dir():
            return c.resolve()
    raise Fail("input", "找不到草稿目录：%s（用法：publish drafts/<日期>-<slug>）" % target)


def cmd_publish(root, args):
    ddir = find_draft(root, args.draft)
    if ddir.parent != (root / "drafts").resolve():
        raise Fail("input", "publish 只接受 drafts/ 下的草稿目录：%s" % args.draft)
    m = DRAFT_RE.match(ddir.name)
    if not m:
        raise Fail("input", "草稿目录名必须是 YYYY-MM-DD-slug：%s" % ddir.name)
    post_src = ddir / "post.md"
    if not post_src.is_file():
        raise Fail("input", "草稿里没有 post.md：%s" % rel(root, ddir))
    name = ddir.name
    text = post_src.read_text(encoding="utf-8")
    front, sep, body = text.partition('\n---\n')
    date_line = re.search(r'^date:\s*(.+)$', front, re.M)
    if not sep or not date_line or not body.strip():
        raise Fail('input', '草稿的文件头、日期或正文缺失')
    if parse_date(date_line[1].strip(' \"\'')).date().isoformat() != m[1]:
        raise Fail('input', '草稿日期和目录不一致，请同步修改目录名')
    refs = set(IMAGE_REF.findall(body))
    images = ddir / 'images'
    if images.is_symlink() or any('/' in n or '\\' in n or (images / n).is_symlink() for n in refs):
        raise Fail('input', '图片应直接存放在草稿 images/ 下，不支持子目录或链接')
    imgs = [images / n for n in sorted(refs)]
    missing = [p.name for p in imgs if not p.is_file()]
    if missing:
        raise Fail('input', '草稿缺图：' + '、'.join('images/' + n for n in missing) + '（补图或删掉引用）')
    post_dst = root / "_posts" / (name + ".md")
    assets_dst = root / "assets/posts" / name
    if post_dst.exists() or (assets_dst.is_dir() and any(assets_dst.iterdir())):
        raise Fail("conflict", "目标已存在，拒绝覆盖：_posts/%s.md 或 assets/posts/%s/" % (name, name))
    check_month(root, m[1], m[2])
    url = front_wechat(text)
    if url and any(front_wechat(f.read_text(encoding="utf-8", errors="ignore")) == url
                   for f in (root / "_posts").glob("*.md")):
        raise Fail("conflict", "这个链接已发布过：%s" % url)
    new_text = front + sep + IMAGE_REF.sub(lambda ref: '](/assets/posts/%s/%s)' % (name, ref[1]), body)
    plan = {"post_file": rel(root, post_dst), "assets_dir": rel(root, assets_dst), "images": len(imgs)}
    if args.preview:
        return {"v": 1, "ok": True, "action": "publish", "preview": True, "draft": rel(root, ddir),
                "warnings": [], "content": new_text, **plan}
    post_dst.parent.mkdir(parents=True, exist_ok=True)
    if imgs:
        assets_dst.mkdir(parents=True, exist_ok=True)
        for p in imgs:
            with p.open('rb') as src, (assets_dst / p.name).open('xb') as dst:
                shutil.copyfileobj(src, dst)
    with post_dst.open('x', encoding='utf-8') as dst:
        dst.write(new_text)
    # Move only the reviewed files; never remove private notes or unreferenced images.
    post_src.unlink()
    for p in imgs:
        p.unlink()
    for folder in (images, ddir):
        if folder.is_dir() and not any(folder.iterdir()):
            folder.rmdir()
    return {"v": 1, "ok": True, "action": "publish", "preview": False, "draft": rel(root, ddir),
            "warnings": [], **plan}


def build_parser():
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--root", help="站点根目录（默认脚本所在仓库；自动化测试用）")
    ap = argparse.ArgumentParser(prog="python tools/import_post.py", epilog=EX,
                                 description="统一文章导入：公众号链接 / Markdown / JSON → 私有草稿 → 显式发布（不做任何 git 操作）。",
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    w = sub.add_parser("wechat", parents=[common], help="公众号链接导入（正文转 Markdown，图片本地化）")
    w.add_argument("url", help="https://mp.weixin.qq.com/... 文章链接")
    w.add_argument("--slug", help="文件名（小写字母/数字/连字符）；默认取链接哈希前 8 位")
    w.add_argument("--html-file", dest="html_file", metavar="HTML", help="改用本地另存的网页（离线/抓取失败时）")
    m = sub.add_parser("markdown", parents=[common], help="Markdown 文件导入（标题取第一个 `# 一级标题`）")
    m.add_argument("file", help="Markdown 成稿")
    m.add_argument("--slug", help="文件名（必填）：小写字母/数字/连字符")
    m.add_argument("--title", help="标题（覆盖文件里的 # 一级标题）")
    m.add_argument("--wechat", help="公众号原文链接（选填，发布后显示「公众号原文」）")
    j = sub.add_parser("json", parents=[common], help="JSON 文件或 stdin 导入（UTF-8）")
    j.add_argument("src", metavar="file.json|-", help="JSON 文件路径；- 表示从标准输入读")
    p = sub.add_parser("publish", parents=[common], help="把 drafts/ 下的草稿发布到 _posts/ 和 assets/posts/")
    p.add_argument("draft", help="草稿目录：drafts/<日期>-<slug>（也可只写日期-slug）")
    p.add_argument("--preview", action="store_true", help="只预览（JSON 里带最终 content），不写任何文件")
    return ap


def run(argv=None):
    args = build_parser().parse_args(argv)
    root = pathlib.Path(args.root).expanduser().resolve() if args.root else ROOT
    try:
        if args.cmd == "wechat":
            result = cmd_wechat(root, args)
        elif args.cmd == "markdown":
            result = cmd_markdown(root, args)
        elif args.cmd == "json":
            result = cmd_json(root, args)
        else:
            result = cmd_publish(root, args)
    except Fail as e:
        print(json.dumps({"v": 1, "ok": False, "action": args.cmd, "error": e.message, "code": e.code},
                         ensure_ascii=False), file=sys.stderr)
        return EXIT[e.code]
    except OSError as e:
        print(json.dumps({"v": 1, "ok": False, "action": args.cmd, "error": "文件系统错误：%s" % e, "code": "io"},
                         ensure_ascii=False), file=sys.stderr)
        return EXIT["io"]
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    configure_stdio()
    sys.exit(run())
