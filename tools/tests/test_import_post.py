#!/usr/bin/env python3
"""import_post.py 的离线自动化测试（unittest，stdlib，无网络）。

运行：python -m unittest discover -s tools/tests -v
用例都在临时目录里操作（--root），不触碰仓库里的 _posts/ drafts/ assets/；
微信图片下载一律用 mock fetch 替代，同时验证本地路径/非 CDN 图片绝不会被读取。
"""
import contextlib, datetime, io, json, os, pathlib, subprocess, sys, tempfile, unittest

HERE = pathlib.Path(__file__).resolve()
TOOLS = HERE.parent.parent          # …/stevensms.github.io/tools
SITE = TOOLS.parent                 # 仓库根（只读，用于断言 .gitignore）
sys.path.insert(0, str(TOOLS))
import import_post  # noqa: E402
import wx2md  # noqa: E402

WECHAT_URL = "https://mp.weixin.qq.com/s/AbCdEf12345"
CDN_IMG = "https://mmbiz.qpic.cn/mmbiz_png/AAA/640?wx_fmt=png"
PNG = b"\x89PNG\r\n\x1a\n" + b"fake-image-bytes"
SECRET = b"SECRET-LOCAL-FILE-CONTENT"
# ct=1767225600 → 2026-01-01 08:00:00 +0800（北京时间）
PAGE_TMPL = """<!DOCTYPE html><html><head><meta charset="utf-8"><title>x</title></head><body>
<h1 class="rich_media_title" id="activity-name">  测试文章 &amp; 标题 </h1>
<div class="rich_media_content" id="js_content" style="visibility:hidden;">
<p>第一段，<strong>加粗</strong>，继续。</p>
<section><p>嵌套段落。</p>{imgs}</section>
<p>图后文字。</p>
</div>
<script nonce="1">var ct = "1767225600";</script>
</body></html>"""


def page_html(imgs=()):
    return PAGE_TMPL.format(imgs="".join('<div><img class="rich_pages" data-src="%s" /></div>' % s for s in imgs))


class Base(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = pathlib.Path(self._tmp.name)
        (self.root / "_posts").mkdir()

    def tearDown(self):
        self._tmp.cleanup()

    def cli(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = import_post.run([*argv, "--root", str(self.root)])
        return code, out.getvalue().strip(), err.getvalue().strip()

    @staticmethod
    def j(text):
        return json.loads(text)

    def write_page(self, imgs=()):
        p = self.root / "page.html"
        p.write_text(page_html(imgs), encoding="utf-8")
        return p

    def mock_fetch(self, fail=False):
        """替换 import_post.fetch：只记录 url，图片内容用 PNG 假数据。"""
        calls = []

        def fake(url, out=None):
            calls.append(url)
            if fail:
                raise import_post.Fail("fetch", "模拟下载失败")
            out.write_bytes(PNG)
            return None

        old = import_post.fetch
        import_post.fetch = fake
        self.addCleanup(setattr, import_post, "fetch", old)
        return calls

    def import_wechat(self, slug=None, imgs=(CDN_IMG,), fail=False):
        page = self.write_page(imgs)
        calls = self.mock_fetch(fail)
        argv = ["wechat", WECHAT_URL, "--html-file", str(page)]
        if slug:
            argv += ["--slug", slug]
        code, out, err = self.cli(*argv)
        self.assertEqual(code, 0, err)
        return self.j(out), calls


class WechatImport(Base):
    def test_import_creates_draft_and_localizes_cdn_images(self):
        result, calls = self.import_wechat("demo-post", imgs=(CDN_IMG, CDN_IMG))
        self.assertEqual(calls, [CDN_IMG])              # 同一张图只下载一次
        self.assertEqual(result["mode"], "wechat")
        self.assertEqual(result["date"], "2026-01-01 08:00:00 +0800")
        self.assertEqual(result["route"], "/writing/2026/01/demo-post/")
        self.assertEqual(result["draft_dir"], "drafts/2026-01-01-demo-post")
        self.assertEqual(result["images"], 1)
        self.assertEqual(result["warnings"], [])
        text = (self.root / "drafts/2026-01-01-demo-post/post.md").read_text(encoding="utf-8")
        self.assertIn('title: "测试文章 & 标题"', text)
        self.assertIn('wechat: "%s"' % WECHAT_URL, text)
        self.assertIn('summary: "第一段，加粗，继续。 嵌套段落。 图后文字。"', text)
        self.assertIn("**加粗**", text)
        self.assertIn("![](images/1.png)", text)
        self.assertNotIn("{IMG", text)
        self.assertEqual((self.root / "drafts/2026-01-01-demo-post/images/1.png").read_bytes(), PNG)
        self.assertEqual(list((self.root / "_posts").iterdir()), [])
        self.assertFalse((self.root / "assets").exists())

    def test_local_and_non_cdn_image_paths_are_never_read(self):
        secret = self.root / "secret.png"
        secret.write_bytes(SECRET)
        result, calls = self.import_wechat("local-skip", imgs=(
            secret.as_uri(), "img.png", "http://mmbiz.qpic.cn/x.png", "https://evil.example/x.png"))
        self.assertEqual(calls, [])                     # 一次网络请求都不发
        self.assertEqual(result["images"], 0)
        self.assertEqual(len(result["warnings"]), 4)
        self.assertTrue(all("跳过" in w for w in result["warnings"]))
        draft = self.root / "drafts/2026-01-01-local-skip"
        self.assertNotIn("![](", (draft / "post.md").read_text(encoding="utf-8"))
        self.assertFalse((draft / "images").exists())
        for f in draft.rglob("*"):                      # 本地文件内容绝不出现在草稿里
            if f.is_file():
                self.assertNotIn(SECRET, f.read_bytes())

    def test_cdn_image_download_failure_warns_and_keeps_loud_ref(self):
        result, calls = self.import_wechat("img-fail", fail=True)
        self.assertEqual(calls, [CDN_IMG])
        self.assertEqual(result["images"], 0)
        self.assertIn("本地化失败", result["warnings"][0])
        text = (self.root / "drafts/2026-01-01-img-fail/post.md").read_text(encoding="utf-8")
        self.assertIn("![](images/1.png)", text)        # 引用保留：发布时会因缺图被拒绝

    def test_blocked_page_reports_manual_ways(self):
        p = self.root / "blocked.html"
        p.write_text("<html><body><h2>环境异常</h2><p>请在微信客户端打开链接</p></body></html>", encoding="utf-8")
        code, out, err = self.cli("wechat", WECHAT_URL, "--html-file", str(p))
        self.assertEqual(code, 4)
        self.assertIn("环境异常", err)
        self.assertIn("--html-file", err)
        self.assertIn("json -", err)
        self.assertFalse(self.j(err)["ok"])
        self.assertFalse((self.root / "drafts").exists())

    def test_wechat_requires_https_wechat_url(self):
        for bad in ("http://mp.weixin.qq.com/s/x", "https://example.com/a"):
            code, out, err = self.cli("wechat", bad, "--slug", "x")
            self.assertEqual(code, 3, bad)
            self.assertIn("mp.weixin.qq.com", err)

    def test_default_slug_is_url_hash(self):
        result, _ = self.import_wechat()
        self.assertEqual(result["slug"], import_post.hashlib.md5(WECHAT_URL.encode()).hexdigest()[:8])

    def test_duplicate_link_refused(self):
        self.import_wechat("demo-post")
        page = self.write_page()
        self.mock_fetch()
        code, out, err = self.cli("wechat", WECHAT_URL, "--slug", "demo-post", "--html-file", str(page))
        self.assertEqual(code, 5)
        self.assertIn("已导入过", err)

    def test_published_link_refused(self):
        (self.root / "_posts/2026-01-01-old.md").write_text(
            '---\ntitle: "旧文"\ndate: "2026-01-01 08:00:00 +0800"\nwechat: "%s"\n---\n\n已发布。\n' % WECHAT_URL,
            encoding="utf-8")
        code, out, err = self.cli("wechat", WECHAT_URL, "--slug", "fresh",
                                  "--html-file", str(self.write_page()))
        self.assertEqual(code, 5)
        self.assertIn("_posts", err)

    def test_route_collision_refused(self):
        (self.root / "_posts/2026-01-15-demo-post.md").write_text('---\ntitle: "x"\n---\n\nx\n', encoding="utf-8")
        code, out, err = self.cli("wechat", WECHAT_URL, "--slug", "demo-post",
                                  "--html-file", str(self.write_page()))
        self.assertEqual(code, 5)
        self.assertIn("路由冲突", err)


class MarkdownJsonImport(Base):
    def md(self, content="# 标题\n\n正文。\n"):
        p = self.root / "a.md"
        p.write_text(content, encoding="utf-8")
        return p

    def test_markdown_title_from_h1_crlf_bom(self):
        md = self.root / "成稿.md"
        md.write_bytes("﻿# 我的第一篇\r\n\r\n正文一。\r\n\r\n正文二。\r\n".encode("utf-8"))
        code, out, err = self.cli("markdown", str(md), "--slug", "my-first", "--wechat", WECHAT_URL)
        self.assertEqual(code, 0, err)
        result = self.j(out)
        today = datetime.datetime.now(import_post.BJ).strftime("%Y-%m-%d")
        self.assertEqual(result["date"], today + result["date"][10:])          # 默认北京时间今天
        self.assertEqual(result["route"], "/writing/%s/%s/my-first/" % (today[:4], today[5:7]))
        self.assertEqual(result["wechat"], WECHAT_URL)
        text = (self.root / result["post_file"]).read_text(encoding="utf-8")
        self.assertIn('title: "我的第一篇"', text)
        self.assertNotIn("# 我的第一篇", text)
        self.assertIn('summary: "正文一。 正文二。"', text)

    def test_markdown_title_override(self):
        code, out, err = self.cli("markdown", str(self.md("# 文件里的标题\n\n正文。\n")),
                                  "--slug", "t", "--title", "外部标题")
        self.assertEqual(code, 0, err)
        text = (self.root / self.j(out)["post_file"]).read_text(encoding="utf-8")
        self.assertIn('title: "外部标题"', text)
        self.assertNotIn("文件里的标题", text)

    def test_markdown_requires_title_slug_body(self):
        code, out, err = self.cli("markdown", str(self.md("没有一级标题。\n")), "--slug", "t")
        self.assertEqual(code, 3)
        self.assertIn("--title", err)
        code, out, err = self.cli("markdown", str(self.md()))
        self.assertEqual(code, 3)
        self.assertIn("--slug", err)
        code, out, err = self.cli("markdown", str(self.md("# 只有标题\n")), "--slug", "t")
        self.assertEqual(code, 3)
        self.assertIn("正文是空的", err)

    def test_illegal_slug_rejected_before_any_write(self):
        for bad in ("../evil", "中文", "a/b", "", "-ab"):
            # 用 --slug=<值> 形式，避免 argparse 把 "-ab" 之类的值当成选项
            code, out, err = self.cli("markdown", str(self.md()), "--slug=" + bad)
            self.assertEqual(code, 3, bad)
            self.assertIn("slug", err)
        self.assertFalse((self.root / "drafts").exists())

    def test_slug_lowercased(self):
        code, out, err = self.cli("markdown", str(self.md()), "--slug", "My-Slug")
        self.assertEqual(code, 0, err)
        self.assertEqual(self.j(out)["slug"], "my-slug")

    def test_json_file_all_fields(self):
        data = {"title": "JSON 稿", "slug": "json-post", "body": "第一段。\n\n第二段。",
                "date": "2026-12-30 09:00:00 +0800", "summary": "自定义摘要。",
                "wechat": WECHAT_URL, "tags": ["a", "b"]}
        f = self.root / "post.json"
        f.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        code, out, err = self.cli("json", str(f))
        self.assertEqual(code, 0, err)
        result = self.j(out)
        self.assertEqual(result["tags"], ["a", "b"])
        text = (self.root / result["post_file"]).read_text(encoding="utf-8")
        self.assertIn('tags: ["a", "b"]', text)
        self.assertIn('summary: "自定义摘要。"', text)
        self.assertTrue(text.endswith("第二段。\n"))

    def test_json_validation_errors(self):
        cases = [
            ('{"title": "t", "body": "b"}', "slug"),
            ('{"slug": "s", "body": "b"}', "title"),
            ('{"title": "t", "slug": "s", "body": "  "}', "body"),
            ('{"title": "t", "slug": "s", "body": "b", "tags": 123}', "tags"),
            ('[1, 2]', "对象"),
            ('{bad json', "解析失败"),
        ]
        for payload, needle in cases:
            f = self.root / "bad.json"
            f.write_text(payload, encoding="utf-8")
            code, out, err = self.cli("json", str(f))
            self.assertEqual(code, 3, payload)
            self.assertIn(needle, err)
        self.assertFalse((self.root / "drafts").exists())

    def test_markdown_duplicate_refused(self):
        md = self.md()
        self.assertEqual(self.cli("markdown", str(md), "--slug", "dup")[0], 0)
        code, out, err = self.cli("markdown", str(md), "--slug", "dup")
        self.assertEqual(code, 5)
        self.assertIn("草稿已存在", err)


class Publish(Base):
    def test_preview_shows_content_without_writing(self):
        self.import_wechat("pub-post")
        draft = "drafts/2026-01-01-pub-post"
        code, out, err = self.cli("publish", draft, "--preview")
        self.assertEqual(code, 0, err)
        r = self.j(out)
        self.assertTrue(r["preview"])
        self.assertEqual(r["post_file"], "_posts/2026-01-01-pub-post.md")
        self.assertIn("第一段", r["content"])                                # 能看见正文
        self.assertIn("](/assets/posts/2026-01-01-pub-post/1.png)", r["content"])
        self.assertNotIn("](images/", r["content"])
        self.assertFalse((self.root / "_posts/2026-01-01-pub-post.md").exists())
        self.assertFalse((self.root / "assets").exists())
        self.assertTrue((self.root / draft / "post.md").exists())           # 草稿原样保留

    def test_publish_moves_files_and_draft_disappears(self):
        self.import_wechat("pub-post")
        draft = "drafts/2026-01-01-pub-post"
        code, out, err = self.cli("publish", "2026-01-01-pub-post")         # 也可只写日期-slug
        self.assertEqual(code, 0, err)
        self.assertEqual(self.j(out)["post_file"], "_posts/2026-01-01-pub-post.md")
        text = (self.root / "_posts/2026-01-01-pub-post.md").read_text(encoding="utf-8")
        self.assertIn("](/assets/posts/2026-01-01-pub-post/1.png)", text)
        self.assertNotIn("](images/", text)
        self.assertEqual((self.root / "assets/posts/2026-01-01-pub-post/1.png").read_bytes(), PNG)
        self.assertFalse((self.root / draft).exists())
        code, out, err = self.cli("publish", draft)
        self.assertEqual(code, 3)
        self.assertIn("找不到草稿目录", err)

    def test_publish_refuses_missing_images_and_overwrite(self):
        ddir = self.root / "drafts/2026-12-30-manual"
        ddir.mkdir(parents=True)
        draft_text = ('---\ntitle: "手工草稿"\ndate: "2026-12-30 10:00:00 +0800"\nsummary: "手工草稿。"\n---\n\n'
                      "正文第一段。\n\n![](images/9.jpg)\n")
        (ddir / "post.md").write_text(draft_text, encoding="utf-8")
        code, out, err = self.cli("publish", "2026-12-30-manual")
        self.assertEqual(code, 3)
        self.assertIn("images/9.jpg", err)
        (ddir / "post.md").write_text(draft_text.replace("![](images/9.jpg)\n", ""), encoding="utf-8")
        target = self.root / "_posts/2026-12-30-manual.md"
        target.write_text("旧内容", encoding="utf-8")
        code, out, err = self.cli("publish", "2026-12-30-manual")
        self.assertEqual(code, 5)
        self.assertIn("拒绝覆盖", err)
        self.assertEqual(target.read_text(encoding="utf-8"), "旧内容")      # 旧内容原样保留

    def test_recheck_route_at_publish(self):
        result, _ = self.import_wechat('same-url')
        (self.root / '_posts/2026-01-12-same-url.md').write_text('旧文', encoding='utf-8')
        self.assertEqual(self.cli('publish', result['draft_dir'])[0], 5)
        self.assertTrue((self.root / result['post_file']).exists())

    def test_unused_attachments_stay_private(self):
        result, _ = self.import_wechat('private')
        d = self.root / result['draft_dir']
        (d / 'images/unused.png').write_bytes(PNG)
        (d / 'notes.md').write_text('仅供审核', encoding='utf-8')
        code, out, err = self.cli('publish', result['draft_dir'])
        self.assertEqual(code, 0, err)
        self.assertFalse((self.root / self.j(out)['assets_dir'] / 'unused.png').exists())
        self.assertTrue((d / 'notes.md').exists())
        self.assertTrue((d / 'images/unused.png').exists())

    def test_publish_outside_drafts_rejected(self):
        stray = self.root / "_posts/2026-01-01-x"
        stray.mkdir()
        code, out, err = self.cli("publish", str(stray))
        self.assertEqual(code, 3)
        self.assertIn("drafts", err)


class CliEndToEnd(Base):
    """用真实 CLI（子进程）跑一遍完整流程：离线 mock 微信 HTML → 草稿 → 预览 → 发布；外加 JSON 标准输入。"""

    def run_cli(self, *argv, stdin_bytes=None):
        env = dict(os.environ, PYTHONIOENCODING="cp1252")  # Windows 管道也要输出 UTF-8
        r = subprocess.run([sys.executable, str(TOOLS / "import_post.py"), *argv, "--root", str(self.root)],
                           input=stdin_bytes, capture_output=True, env=env)
        return r.returncode, r.stdout.decode("utf-8").strip(), r.stderr.decode("utf-8").strip()

    def test_end_to_end_wechat_draft_preview_publish_and_json_stdin(self):
        secret = self.root / "secret.png"
        secret.write_bytes(SECRET)
        page = self.write_page((secret.as_uri(), "img.png"))                # 本地路径必须被跳过
        code, out, err = self.run_cli("wechat", WECHAT_URL, "--slug", "e2e-post", "--html-file", str(page))
        self.assertEqual(code, 0, err)
        result = self.j(out)
        self.assertEqual(result["draft_dir"], "drafts/2026-01-01-e2e-post")
        self.assertEqual(result["images"], 0)
        self.assertEqual(len(result["warnings"]), 2)
        draft = self.root / "drafts/2026-01-01-e2e-post"
        self.assertNotIn("![](", (draft / "post.md").read_text(encoding="utf-8"))
        code, out, err = self.run_cli("publish", "drafts/2026-01-01-e2e-post", "--preview")
        self.assertEqual(code, 0, err)
        self.assertIn("第一段", self.j(out)["content"])
        self.assertFalse((self.root / "_posts/2026-01-01-e2e-post.md").exists())
        code, out, err = self.run_cli("publish", "drafts/2026-01-01-e2e-post")
        self.assertEqual(code, 0, err)
        post = self.root / "_posts/2026-01-01-e2e-post.md"
        self.assertIn('title: "测试文章 & 标题"', post.read_text(encoding="utf-8"))
        for f in self.root.rglob("*"):                                      # 本地文件内容从未被复制
            if f.is_file() and f != secret:
                self.assertNotIn(SECRET, f.read_bytes())
        payload = json.dumps({"title": "标准输入稿", "slug": "stdin-post", "body": "来自 stdin。",
                              "date": "2026-12-31"}, ensure_ascii=False).encode("utf-8")
        code, out, err = self.run_cli("json", "-", stdin_bytes=payload)
        self.assertEqual(code, 0, err)
        self.assertEqual(self.j(out)["draft_dir"], "drafts/2026-12-31-stdin-post")


class Compat(Base):
    def test_wx2md_shim_delegates_to_import_post(self):
        calls = []
        old_run, old_argv = import_post.run, sys.argv
        import_post.run = lambda argv: calls.append(argv) or 0
        sys.argv = ["wx2md.py", WECHAT_URL, "shim-post"]
        try:
            with contextlib.redirect_stderr(io.StringIO()):
                code = wx2md.main()
        finally:
            import_post.run, sys.argv = old_run, old_argv
        self.assertEqual(code, 0)
        self.assertEqual(calls, [["wechat", WECHAT_URL, "--slug", "shim-post"]])

    def test_wx2md_help_still_works(self):
        old_argv = sys.argv
        sys.argv = ["wx2md.py", "--help"]
        out = io.StringIO()
        try:
            with contextlib.redirect_stdout(out):
                code = wx2md.main()
        finally:
            sys.argv = old_argv
        self.assertEqual(code, 0)
        self.assertIn("import_post.py", out.getvalue())

    def test_gitignore_keeps_drafts_private(self):
        self.assertIn("drafts/", (SITE / ".gitignore").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
