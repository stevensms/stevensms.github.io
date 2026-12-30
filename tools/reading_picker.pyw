"""Local-only WeRead bookshelf picker. Run with Python 3.11+ and Tk."""
import concurrent.futures
import tkinter as tk
from tkinter import messagebox, ttk
import webbrowser

import update_reading as reading


class Picker:
    def __init__(self, root):
        self.root = root
        root.title("微信读书 · 我的书架")
        root.minsize(850, 560)
        self.worker = concurrent.futures.ThreadPoolExecutor(max_workers=1)
        self.rows = {}
        self.totals = {}
        local = reading.snapshot()
        self.original = local["current"]
        self.selected = [(reading.identity(book), book["title"]) for book in local["current"]]
        self.notes = {reading.identity(book): {field: book[field] for field in reading.NOTE_FIELDS if book.get(field)}
                      for book in local["current"]}
        self.sync = tk.BooleanVar(value=False)
        self.stats = tk.StringVar(value=f"本地快照 {local['updated']}　{reading.summary(local)}")
        self.status = tk.StringVar(value="获取候选后双击选书。窗口中临时输入的密钥不会保存。")
        self.search = tk.StringVar()
        try:
            key = reading.api_key()
        except (reading.ReadingError, OSError, UnicodeError):
            key = ""
            self.status.set("无法读取本机密钥，请重新配置或在上方临时输入。")
        self.key = tk.StringVar(value=key)

        frame = ttk.Frame(root, padding=18)
        frame.pack(fill="both", expand=True)
        auth = ttk.Frame(frame)
        auth.pack(fill="x")
        ttk.Label(auth, text="微信读书 API Key").pack(side="left")
        self.key_entry = ttk.Entry(auth, textvariable=self.key, show="*")
        self.key_entry.pack(side="left", fill="x", expand=True, padx=8)
        self.key_entry.bind("<Return>", lambda event: self.load())
        self.key.trace_add("write", self.reset_account)
        ttk.Button(auth, text="获取密钥 ↗", command=lambda: webbrowser.open(
            "https://weread.qq.com/r/weread-skills#setup")).pack(side="left", padx=(0, 6))
        self.load_button = ttk.Button(auth, text="获取候选", command=self.load)
        self.load_button.pack(side="left")
        ttk.Label(frame, textvariable=self.stats).pack(anchor="w", pady=12)

        filters = ttk.Frame(frame)
        filters.pack(fill="x", pady=(0, 6))
        ttk.Label(filters, text="书名或作者").pack(side="left")
        ttk.Entry(filters, textvariable=self.search, width=30).pack(side="left", padx=8)
        self.search.trace_add("write", lambda *_: self.render())
        self.add_button = ttk.Button(filters, text="加入书架 ↓", command=self.add)
        self.add_button.pack(side="right")
        self.time_button = ttk.Button(filters, text="查单书累计时长", command=self.lookup)
        self.time_button.pack(side="right", padx=6)
        table = ttk.Frame(frame)
        table.pack(fill="both", expand=True)
        columns = {"书名": 245, "作者": 140, "本年时长": 115, "累计时长": 115, "最近阅读": 110, "状态": 70}
        self.tree = ttk.Treeview(table, show="headings", columns=list(columns), height=10, selectmode="browse")
        for title, width in columns.items():
            self.tree.heading(title, text=title, anchor="w")
            self.tree.column(title, width=width, anchor="w")
        scroll = ttk.Scrollbar(table, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.tree.pack(side="left", fill="both", expand=True)
        self.tree.bind("<Double-1>", lambda event: self.add() if self.tree.identify_row(event.y) else None)
        self.tree.bind("<Return>", lambda event: self.add())
        ttk.Label(frame, text="本年时长仅限微信读书年榜，其他书按最近阅读排列。— 表示未提供或未查询。",
                  foreground="#596575").pack(anchor="w", pady=(6, 14))

        toolbar = ttk.Frame(frame)
        toolbar.pack(fill="x")
        self.count = ttk.Label(toolbar)
        self.count.pack(side="left")
        self.save_button = ttk.Button(toolbar, text="保存到本地", command=self.save)
        self.save_button.pack(side="right")
        ttk.Button(toolbar, text="书评与推荐", command=self.annotate).pack(side="right", padx=4)
        for text, step in [("移除", 0), ("下移", 1), ("上移", -1)]:
            ttk.Button(toolbar, text=text, width=6, command=lambda step=step: self.edit(step)).pack(side="right", padx=4)
        ttk.Checkbutton(toolbar, text="刷新全部时长和推荐率", variable=self.sync).pack(side="right", padx=8)
        selection = ttk.Frame(frame)
        selection.pack(fill="x", pady=6)
        self.chosen = tk.Listbox(selection, height=6, exportselection=False, font="TkDefaultFont")
        selected_scroll = ttk.Scrollbar(selection, orient="vertical", command=self.chosen.yview)
        self.chosen.configure(yscrollcommand=selected_scroll.set)
        selected_scroll.pack(side="right", fill="y")
        self.chosen.pack(side="left", fill="x", expand=True)
        self.chosen.bind("<Delete>", lambda event: self.edit(0))
        self.chosen.bind("<Double-1>", lambda event: self.annotate())
        self.chosen.bind("<Return>", lambda event: self.annotate())
        self.render_chosen()
        ttk.Label(frame, textvariable=self.status, foreground="#2059c4").pack(anchor="w")
        self.busy = False

    def reset_account(self, *_):
        self.rows.clear()
        self.totals.clear()
        self.render()
        self.status.set("点击「获取候选」读取书架。")

    def run(self, operation, done):
        if self.busy:
            return
        self.busy = True
        self.status.set("正在连接微信读书…")
        controls = (self.load_button, self.key_entry, self.add_button, self.time_button, self.save_button)
        for control in controls:
            control.state(["disabled"])
        future = self.worker.submit(operation)

        def poll():
            if not future.done():
                self.root.after(100, poll)
                return
            self.busy = False
            for control in controls:
                control.state(["!disabled"])
            try:
                done(future.result())
            except reading.ReadingError as error:
                self.status.set(str(error))
            except Exception:
                self.status.set("操作失败，请检查网络、数据格式和本地写入权限。")

        self.root.after(100, poll)

    def load(self):
        key = self.key.get().strip()
        if not key:
            self.status.set("请先输入微信读书 API Key。")
            self.key_entry.focus_set()
            return

        def loaded(result):
            stats, rows = result
            self.rows = {row["id"]: row for row in rows}
            self.totals.clear()
            self.stats.set("微信读书　" + reading.summary(stats))
            self.search.set("")
            self.status.set(f"共 {len(rows)} 本候选。已过滤私密、童书等条目，尚未写入网站。")

        self.run(lambda: reading.candidates(key), loaded)

    def render(self):
        query = self.search.get().strip().casefold()
        self.tree.delete(*self.tree.get_children())
        for book_id, row in self.rows.items():
            if query in (row["title"] + row["author"]).casefold():
                self.tree.insert("", "end", iid=book_id, values=(row["title"], row["author"],
                                 reading.duration(row["annual"]), reading.duration(self.totals.get(book_id)),
                                 row["last_read"] or "—", "读完" if row["finished"] else "—"))

    def lookup(self):
        if not self.tree.selection():
            self.status.set("请先选中一本候选书。")
            return
        book_id = self.tree.selection()[0]
        key = self.key.get().strip()

        def received(total):
            self.totals[book_id] = total
            if self.tree.exists(book_id):
                self.tree.set(book_id, "累计时长", reading.duration(total))
            self.status.set("仅上架的书会展示累计时长。" if total is not None else "微信读书未提供此书累计时长。")

        self.run(lambda: reading.book_time(key, book_id), received)

    def render_chosen(self, active=None):
        self.count.configure(text=f"书架 {len(self.selected)} 本 · 前 {reading.HOME_COUNT} 本上首页")
        self.chosen.delete(0, "end")
        for number, (book_id, title) in enumerate(self.selected, 1):
            notes = self.notes.get(book_id, {})
            labels = ("［推荐］" if notes.get("recommendation") else "") + ("［书评］" if notes.get("review") else "")
            self.chosen.insert("end", f"{number}.  {labels}{title}")
        if active is not None and self.selected:
            active = min(active, len(self.selected) - 1)
            self.chosen.selection_set(active)
            self.chosen.see(active)

    def annotate(self):
        if self.busy:
            return
        if not self.chosen.curselection():
            self.status.set("请先选中下方书架中的一本书。")
            return
        index = self.chosen.curselection()[0]
        book_id, title = self.selected[index]
        current = self.notes.get(book_id, {})
        dialog = tk.Toplevel(self.root)
        dialog.title("书评与推荐")
        dialog.transient(self.root)
        panel = ttk.Frame(dialog, padding=16)
        panel.pack(fill="both", expand=True)
        ttk.Label(panel, text=title, wraplength=520).pack(anchor="w")
        ttk.Label(panel, text="推荐理由（填写即标为「我推荐」，留空取消）").pack(anchor="w", pady=(14, 4))
        reason = ttk.Entry(panel)
        reason.insert(0, current.get("recommendation", ""))
        reason.pack(fill="x")
        ttk.Label(panel, text="我的书评（纯文本，可分段）").pack(anchor="w", pady=(12, 4))
        review = tk.Text(panel, height=10, width=68, wrap="char", undo=True, font="TkDefaultFont")
        review.insert("1.0", current.get("review", ""))
        review.pack(fill="both", expand=True)

        def apply_notes():
            self.notes[book_id] = {"recommendation": reason.get().strip(), "review": review.get("1.0", "end").strip()}
            self.render_chosen(index)
            self.status.set("书评已暂存，请点击「保存到本地」写入书架。")
            dialog.destroy()

        footer = ttk.Frame(panel)
        footer.pack(fill="x", pady=(12, 0))
        ttk.Label(footer, text="仅填写愿意在网站公开的内容。").pack(side="left")
        ttk.Button(footer, text="应用", command=apply_notes).pack(side="right")
        ttk.Button(footer, text="取消", command=dialog.destroy).pack(side="right", padx=6)
        dialog.bind("<Escape>", lambda event: dialog.destroy())
        dialog.grab_set()
        reason.focus_set()

    def add(self):
        if self.busy or not self.tree.selection():
            return
        book_id = self.tree.selection()[0]
        if any(book_id == selected_id for selected_id, _ in self.selected):
            self.status.set("这本书已经在书架中。")
        else:
            self.selected.append((book_id, self.rows[book_id]["title"]))
            self.render_chosen(len(self.selected) - 1)
            self.status.set("已加入待保存列表。")

    def edit(self, step):
        if self.busy or not self.chosen.curselection():
            return
        index = self.chosen.curselection()[0]
        dest = index + step
        if not 0 <= dest < len(self.selected):
            return
        item = self.selected.pop(index)
        if step:
            self.selected.insert(dest, item)
        self.render_chosen(dest)
        self.status.set("已调整待保存列表。")

    def save(self):
        ids = [book_id for book_id, _ in self.selected]
        if not ids or (self.rows and not all(book_id in self.rows for book_id in ids)):
            self.status.set("请至少保留一本可展示的候选书，移除不在候选中的旧书。")
            return
        if self.original != reading.snapshot()["current"]:
            self.status.set("本地书架已变化，请先复制未保存的书评，再重新打开选书工具。")
            return
        key = self.key.get().strip()
        if not key:
            self.status.set("请先提供微信读书 API Key，以便重新核对书籍的公开状态。")
            return
        titles = "\n".join(title for _, title in self.selected[:reading.HOME_COUNT])
        prompt = (f"保存 {len(ids)} 本书，首页展示：\n\n{titles}\n\n"
                  "书评、推荐理由、累计时长和读完状态将进入网站数据。\n移除书籍也将移除对应书评。不会提交或发布。")
        if not messagebox.askokcancel("确认书架", prompt):
            return
        sync = self.sync.get()

        def saved(stats):
            self.original = reading.snapshot()["current"]
            self.sync.set(False)
            self.stats.set("已保存　" + reading.summary(stats))
            self.status.set("已更新 _data/reading.json。重新构建 Jekyll 即可预览，尚未上线。")

        self.run(lambda: reading.select(key, ids, notes=self.notes, sync=sync), saved)


if __name__ == "__main__":
    window = tk.Tk()
    Picker(window)
    window.mainloop()
