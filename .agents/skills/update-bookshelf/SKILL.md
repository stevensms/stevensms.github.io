---
name: update-bookshelf
description: 维护本站微信读书书架。用于查找候选书、增删或重排首页精选与完整书单、刷新年度和单书统计、更新个人书评与推荐理由，并验证 Jekyll 展示。不用于修改微信读书账号内的书架。
---

# 更新个人网站书架

在包含 `_config.yml` 和 `tools/update_reading.py` 的仓库根目录执行。先看 `git status --short`、`_data/reading.json` 的 `current` 和 `WRITING.md` 的「微信读书」章节。保留用户已有改动；书籍用字符串 `id` 识别，不按标题或位置匹配。

## 按意图选择操作

使用 Python 3.11+。Windows 上优先使用当前用户的 Windows Python，不要默认切到 WSL：脚本优先读取 `WEREAD_API_KEY`，其次自动读取 Windows 用户加密的本机配置。未授权或密钥不可用时停下，请用户在自己的交互式终端运行 `python tools/update_reading.py configure`。不要要求在聊天中发送密钥，不读取或打印密钥文件，不把密钥写入站点、Git 或日志。

- **只找书或让用户挑选**：运行 `python tools/update_reading.py list --query "书名或作者" --limit 12`，也可省略 `--query`。只展示相关候选的书名、作者、ID 和可用的本年时长。年榜未收录不代表时长为零。没有明确选择时，不改书单。
- **只更新年度统计**：运行 `python tools/update_reading.py stats`。**刷新当前书架**（含单书累计时长、读完状态、资深会员推荐率和年度汇总）：运行 `python tools/update_reading.py sync`，不要用 `select` 代替。年度含听书，单书累计跨年，两者不能相加比较。
- **增删、替换、排序**：先列出现有有序 ID 和目标差异，核对同名书、作者和版本。`python tools/update_reading.py select ID1 ID2 ...` 会**整表替换**，参数必须是目标书单的全部 ID，不能只传新增的书。前 4 本显示在首页，其余仍在 `/reading/`。仅调整首页时，保留其他书的相对顺序。移除会同时删除该书评和推荐理由；有歧义或将意外丢失内容时先确认。也可让用户用 `python tools/reading_picker.pyw` 选书。
- **书评或推荐**：仅修改对应书的 `review`（个人书评）或 `recommendation`（推荐理由）纯文本字段，清空时移除字段。只使用用户提供或确认的观点；没有本人观点就不要代写成「我推荐」。根据公开点评整理的摘要只放 `reader_summary`，注明 AI 整理，已有个人书评优先展示。不要保存原始点评、昵称、私人笔记、最近阅读日期或整份候选列表。平台推荐率不是站主评分。

## 自动提名与批准（线上运行时）

站点启用 Actions 后，`tools/reading_review.py` 会在每周一 `propose` 出提名 Issue，并在仓库主评论批准后由 `reading-apply.yml` 执行更新（`comment` / `close` 子命令）。只有 `stevensms` 本人的回复有效；忽略台账在 `_data/reading-suggestions.json`。人工流程（picker / `select`）仍是权威操作方式，与自动化共用 `_data/reading.json`；动手前先 `git pull` 同步最新 `main`，避免与 Actions 的提交互相覆盖。

## 验证与交付

1. 查看 `git diff -- _data/reading.json` 和 `git status --short -- assets/reading`。核对书单顺序、前 4 本、书评归属、本站封面文件和微信读书链接。私密书、童书、不可见书不手工绕过过滤。接口失败或书已转私密时保留现场并报告；不要把同步失败解释为下架成功。
2. 用 `jekyll build` 构建（项目有 Bundler 环境时用 `bundle exec jekyll build`），检查 `/`、`/reading/` 和 `/reading/#book-ID`。首页只列前 4 本；书评和封面视图、搜索与筛选应可用。`python build.py` 只生成小卖部，不构建书架。修改同步逻辑时运行 `python -m unittest discover -s tools/tests -p test_update_reading.py`。
3. 简报变更、统计口径、已验证和未验证项。默认仅改本地；提交、推送、上线或改定时任务均须明确授权。获准提交时按路径加入数据和新封面，不加入本机密钥或候选缓存。
