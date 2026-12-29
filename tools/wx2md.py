#!/usr/bin/env python3
"""Convert a published WeChat article (mp.weixin.qq.com/s/...) into a Jekyll post.

Usage:  python3 tools/wx2md.py <article-url> [slug]
Writes _posts/YYYY-MM-DD-<slug>.md and downloads images to assets/posts/<date>-<slug>/
(WeChat images refuse hotlinking, so they must be stored locally.)
"""
import html, json, pathlib, re, subprocess, sys, datetime, hashlib
from html.parser import HTMLParser

ROOT = pathlib.Path(__file__).resolve().parent.parent
UA = ("Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 "
      "(KHTML, like Gecko) Mobile/15E148 MicroMessenger/8.0.47")


def fetch(url, out=None):
    cmd = ["curl", "-sL", "-m", "60", "-A", UA, "-e", "https://mp.weixin.qq.com/", url]
    if out:
        subprocess.run(cmd + ["-o", str(out)], check=True)
        return None
    return subprocess.run(cmd, check=True, capture_output=True).stdout.decode("utf-8", "ignore")


class MD(HTMLParser):
    BLOCK = {"p", "section", "div", "h1", "h2", "h3", "h4", "blockquote", "li", "figure"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out, self.buf, self.stack, self.imgs = [], [], [], []
        self.bold = 0
        self.spans = []

    def flush(self, prefix=""):
        text = "".join(self.buf).replace("\u00a0", " ")
        text = re.sub(r"[ \t]+", " ", text).strip()
        text = re.sub(r"\*\*(\s*)\*\*", r"\1", text)
        text = re.sub(r"\*\*\s+", "**", text) if text.count("**") % 2 == 0 else text.replace("**", "")
        if text and text not in ("**", "****"):
            self.out.append(prefix + text)
        self.buf = []

    def prefix(self):
        for t in reversed(self.stack):
            if t in ("h1", "h2"): return "## "
            if t in ("h3", "h4"): return "### "
            if t == "blockquote": return "> "
            if t == "li": return "- "
        return ""

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in self.BLOCK:
            self.flush(self.prefix())
        style = (a.get("style") or "").replace(" ", "")
        if tag in ("strong", "b") or (tag == "span" and re.search(r"font-weight:(bold|[6-9]00)", style)):
            self.bold += 1; self.spans.append(True); self.buf.append("**")
        elif tag == "span":
            self.spans.append(False)
        if False:
            pass
        elif tag == "a" and (a.get("href") or "").startswith("http"):
            self.href = a["href"]; self.buf.append("[")
        elif tag == "br":
            self.flush(self.prefix())
        elif tag == "img":
            src = a.get("data-src") or a.get("src") or ""
            if src.startswith("http"):
                self.flush(self.prefix())
                self.imgs.append(src)
                self.out.append(f"![]({{IMG{len(self.imgs) - 1}}})")
        if tag in self.BLOCK:
            self.stack.append(tag)

    def handle_endtag(self, tag):
        if tag in ("strong", "b") and self.bold:
            self.bold -= 1; self.buf.append("**")
        elif tag == "span" and self.spans and self.spans.pop() and self.bold:
            self.bold -= 1; self.buf.append("**")
        if tag == "a" and getattr(self, "href", None):
            self.buf.append(f"]({self.href})"); self.href = None
        if tag in self.BLOCK:
            self.flush(self.prefix())
            if tag in self.stack:
                while self.stack and self.stack.pop() != tag:
                    pass

    def handle_data(self, data):
        self.buf.append(data)


def main():
    url = sys.argv[1]
    page = fetch(url)
    title = re.search(r'<h1[^>]*id="activity-name"[^>]*>(.*?)</h1>', page, re.S)
    title = html.unescape(re.sub(r"<[^>]+>", "", title.group(1))).strip() if title else "未命名"
    ct = re.search(r'var ct = "(\d+)"', page)
    ts = datetime.datetime.fromtimestamp(int(ct.group(1)), datetime.timezone(datetime.timedelta(hours=8))) if ct \
        else datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8)))
    body = re.search(r'id="js_content"[^>]*>(.*?)</div>\s*<script', page, re.S)
    if not body:
        raise SystemExit("找不到正文（文章可能已删除，或需要在微信内打开）")
    p = MD(); p.feed(body.group(1)); p.flush()

    slug = sys.argv[2] if len(sys.argv) > 2 else hashlib.md5(url.encode()).hexdigest()[:8]
    date = ts.strftime("%Y-%m-%d")
    img_dir = ROOT / f"assets/posts/{date}-{slug}"
    lines = p.out
    for i, src in enumerate(p.imgs):
        ext = re.search(r"wx_fmt=(\w+)", src)
        ext = (ext.group(1) if ext else "jpg").replace("jpeg", "jpg")
        img_dir.mkdir(parents=True, exist_ok=True)
        fetch(src, img_dir / f"{i + 1}.{ext}")
        lines = [l.replace(f"{{IMG{i}}}", f"/assets/posts/{date}-{slug}/{i + 1}.{ext}") for l in lines]
    # Drop trailing "原文链接 …" style footers and empty bold markers
    lines = [l for l in lines if not re.fullmatch(r"\**\s*\**", l)]
    plain = re.sub(r"[*>#\-!\[\]()]", "", " ".join(l for l in lines if not l.startswith("![")))
    summary = plain[:70].rstrip("，。、；： ") + "…"

    fm = {"title": title, "date": ts.strftime("%Y-%m-%d %H:%M:%S +0800"), "summary": summary, "wechat": url}
    head = "---\n" + "".join(f"{k}: {json.dumps(v, ensure_ascii=False)}\n" for k, v in fm.items()) + "---\n\n"
    out = ROOT / f"_posts/{date}-{slug}.md"
    out.parent.mkdir(exist_ok=True)
    out.write_text(head + "\n\n".join(lines) + "\n")
    print(out, len(lines), "paragraphs,", len(p.imgs), "images")


if __name__ == "__main__":
    main()
