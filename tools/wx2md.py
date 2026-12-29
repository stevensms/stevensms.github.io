#!/usr/bin/env python3
"""兼容入口（旧命令）：python tools/wx2md.py <文章链接> [slug]

参数保持不变，但行为已统一到 tools/import_post.py：
- 现在只在 drafts/<日期>-<slug>/ 生成私有草稿（Git 忽略、不会上线），不再直接写 _posts/；
- 检查草稿后显式发布：python tools/import_post.py publish drafts/<日期>-<slug>

新入口（推荐）：python tools/import_post.py --help
支持 Markdown 文件、JSON（文件/标准输入）、离线 --html-file、预览与显式发布。
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import import_post


def main():
    args = sys.argv[1:]
    if not args or args[0] in ("-h", "--help"):
        print(__doc__.strip())
        return 0
    url, rest = args[0], args[1:]
    if len(rest) > 1:
        print("用法: python tools/wx2md.py <文章链接> [slug]", file=sys.stderr)
        return 2
    new_argv = ["wechat", url] + (["--slug", rest[0]] if rest else [])
    print("[wx2md] 已统一到 import_post.py：先只生成私有草稿，确认后用 publish 发布。", file=sys.stderr)
    return import_post.run(new_argv)


if __name__ == "__main__":
    import_post.configure_stdio()
    sys.exit(main())
