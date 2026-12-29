# 写作投稿规范（给写公众号的 Agent 和人看）

网站会把仓库 `_posts/` 目录里的每个 Markdown 文件生成一篇文章。推送到 `main` 分支后，大约 1 分钟上线。

## 文件名

`_posts/YYYY-MM-DD-slug.md`

- 日期用发表当天的日期（北京时间）。
- slug 只用小写英文、数字和连字符，例如 `2026-12-30-ai-agent-boundary.md`。它会成为网址的一部分：`/writing/2026/12/ai-agent-boundary/`。

## 文件头（front matter）

```markdown
---
title: "边界认知决定了你是否能用好AI"
date: 2026-12-30 21:30:00 +0800
summary: "一两句话的摘要，显示在首页列表里，70 字以内。"
wechat: "https://mp.weixin.qq.com/s/xxxxxxxx"
---
```

| 字段 | 必填 | 说明 |
|---|---|---|
| title | 是 | 和公众号标题一致 |
| date | 是 | 带时区 `+0800` |
| summary | 建议填 | 不填就自动截取正文开头 |
| wechat | 选填 | 公众号原文链接，文章页会显示「公众号原文」 |

## 正文

- 标准 Markdown 格式。一句一段的写法照常可用：段落之间空一行，段内换行也会保留。
- 加粗用 `**…**`，小标题用 `## `，引用用 `> `。
- 图片放在 `assets/posts/<文件名去掉 .md>/`，正文里用绝对路径引用：`![](/assets/posts/2026-12-30-ai-agent-boundary/1.jpg)`。不要直接引用微信图床的地址，微信会拦截外站引用，图片显示不出来。
- 不要写公司名、同事真名、孩子名字、家庭住址、持仓数字。

## 只有公众号链接时

```bash
python3 tools/wx2md.py "https://mp.weixin.qq.com/s/xxxx" my-slug
```

这条命令会抓取正文，转成 Markdown，并把图片下载到本地，生成 `_posts/` 文件。转换后先检查一遍，再提交。

## 侧栏数据

- 在读：运行 `WEREAD_API_KEY=… python3 tools/update_reading.py` 刷新 `_data/reading.json`。私密书和童书不会公开。
- 运动：编辑 `_data/sport.json`，格式见 `_data/sport.example.json`。文件不存在时，侧栏不显示运动这一块。
- 作品：编辑 `_data/works.json`。
