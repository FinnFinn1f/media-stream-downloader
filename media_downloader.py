# -*- coding: utf-8 -*-
"""流媒体下载器（桌面界面）。

基于 yt-dlp 的图形界面：输入网址即可下载视频或音频，
支持 YouTube、Bilibili、Twitter/X、Vimeo 等 1000+ 网站。
可在安卓 Termux 中运行的网页版见 downloader/server.py。
"""
import os
import queue
import sys
import threading
import time

import tkinter as tk
from tkinter import ttk, filedialog, messagebox

try:
    import yt_dlp
    from yt_dlp.utils import DownloadCancelled
except ImportError:
    sys.exit("缺少 yt-dlp，请先运行:  pip install yt-dlp\n"
             "yt-dlp is required:  pip install yt-dlp")

try:
    from downloader.core import (AUDIO_BITRATES, AUDIO_FORMATS, BROWSERS, QUALITIES, build_opts, default_download_dir,
                                 extract_urls, find_ffmpeg, human_size, human_time, load_settings, normalize_options,
                                 open_folder, save_settings)
    from downloader.i18n import LANGS, detect_system_lang, t
except ImportError as e:
    sys.exit(f"找不到程序文件 / missing module: {e}\n"
             "请让 media_downloader.py 和 downloader 文件夹待在一起。\n"
             "Keep media_downloader.py next to the downloader folder.")

APP_TITLE_KEY = "app.title"
# 选项卡片左侧那一列的标签，宽度按它们的实际文案确定
OPTION_LABELS = ("opt.mode", "gui.save_to", "opt.browser")

# ---------- 配色与字体 ----------
BG = "#f4f5f7"
CARD = "#ffffff"
TEXT = "#1f2937"
MUTED = "#6b7280"
BORDER = "#d1d5db"
ACCENT = "#2563eb"
ACCENT_DARK = "#1d4ed8"
OK = "#16a34a"
WARN = "#d97706"
ERROR = "#dc2626"
FONT = ("Microsoft YaHei UI", 10)
FONT_BOLD = ("Microsoft YaHei UI", 10, "bold")
FONT_TITLE = ("Microsoft YaHei UI", 15, "bold")
FONT_MONO = ("Consolas", 9)


def _make_icon(size, color_at):
    """按像素生成一张小图标；没有颜色的位置填卡片底色"""
    rows = [[color_at(x, y) or CARD for x in range(size)] for y in range(size)]
    img = tk.PhotoImage(width=size, height=size)
    img.put(rows)
    return img


def _radio_icon(ring, dot):
    def color_at(x, y):
        d = ((x - 7.5) ** 2 + (y - 7.5) ** 2) ** 0.5
        if d > 7.5:
            return None
        if d > 5.8:
            return ring
        return ring if dot and d < 3.2 else CARD
    return color_at


def _check_marks():
    """勾号由两段线拼成，各加粗一像素"""
    pts = set()
    for (x0, y0), (x1, y1) in (((4, 8), (7, 11)), ((7, 11), (12, 5))):
        for i in range(101):
            x = round(x0 + (x1 - x0) * i / 100)
            y = round(y0 + (y1 - y0) * i / 100)
            pts |= {(x, y), (x + 1, y), (x, y + 1)}
    return pts


_CHECK_MARKS = _check_marks()


def _check_icon(border, checked):
    def color_at(x, y):
        last, r = 15, 3.5  # 圆角半径
        dx = max(r - x, 0, x - (last - r))
        dy = max(r - y, 0, y - (last - r))
        d = (dx * dx + dy * dy) ** 0.5
        if d > r + 0.3:
            return None
        if checked:
            return "white" if (x, y) in _CHECK_MARKS else border
        return border if d > r - 1 else CARD
    return color_at


class QueueLogger:
    """把 yt-dlp 的警告/错误转发到 UI 队列"""

    def __init__(self, q):
        self._q = q

    def debug(self, msg):
        pass

    def warning(self, msg):
        self._q.put(("warn", msg))

    def error(self, msg):
        self._q.put(("error", msg))


class DownloaderApp:
    def __init__(self, root):
        self.root = root
        self.q = queue.Queue()
        self.worker = None
        self.cancel_flag = threading.Event()
        self.ffmpeg = find_ffmpeg()
        self.settings = load_settings()
        self._cur_title = ""
        self._task_files = []  # 当前任务产出的文件，仅在工作线程里读写
        self._indeterminate = False
        self._status_key = None
        self._texts = []  # (控件, 文案 key)，切换语言时统一刷新
        self._combos = []  # (种类, 下拉框, 变量, 默认 id)
        self.lang = self._resolve_lang()
        self._build_style()
        self._build_ui()
        self._apply_settings()
        self._on_mode_change()
        self._apply_texts()
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)
        self.root.after(100, self._poll_queue)

    def t(self, key, **kwargs):
        return t(self.lang, key, **kwargs)

    # ---------- 多语言 ----------
    def _resolve_lang(self):
        setting = self.settings.get("lang", "auto")
        return setting if setting in LANGS else detect_system_lang()

    def _entries(self, kind):
        """下拉框的 (id, 显示文字) 列表"""
        if kind == "quality":
            return [(qid, self.t("opt.quality." + qid)) for qid in QUALITIES]
        if kind == "fmt":
            return [(fmt, self.t("opt.fmt." + fmt)) for fmt in AUDIO_FORMATS]
        if kind == "bitrate":
            return [(rate, rate) for rate in AUDIO_BITRATES]
        if kind == "browser":
            return [(browser or "none", self.t("opt.browser." + (browser or "none"))) for browser in BROWSERS]
        return [("auto", self.t("app.lang.auto")), ("zh", "简体中文"), ("en", "English")]

    def _fill_combo(self, combo, var, kind, current_id):
        entries = self._entries(kind)
        combo.config(values=[label for _, label in entries])
        var.set(dict(entries).get(current_id, entries[0][1]))

    def _combo_id(self, var, kind, default):
        for cid, label in self._entries(kind):
            if label == var.get():
                return cid
        return default

    def on_lang_change(self, event=None):
        choice = self._combo_id(self.lang_var, "lang", "auto")
        self.settings["lang"] = choice
        self._save_settings()
        current = [self._combo_id(var, kind, default) for kind, _, var, default in self._combos]
        self.lang = self._resolve_lang()
        self._apply_texts()
        for (kind, combo, var, default), cid in zip(self._combos, current):
            self._fill_combo(combo, var, kind, cid)
        if self._status_key and not self._busy():
            self.status_var.set(self.t(self._status_key))

    def _apply_texts(self):
        for widget, key in self._texts:
            widget.config(text=self.t(key))
        self.root.title(self.t(APP_TITLE_KEY))
        self._update_ffmpeg_badge()
        # 英文文案比中文长：标签列按实际文案留足宽度，窗口不够宽时放宽，避免控件被挤压
        self.root.update_idletasks()
        labels = [w for w, key in self._texts if key in OPTION_LABELS]
        self._opt.columnconfigure(0, minsize=max(w.winfo_reqwidth() for w in labels) + 12)
        self.root.update_idletasks()
        needed = self.root.winfo_reqwidth()
        if needed > self.root.winfo_width():
            self.root.geometry(f"{needed}x{self.root.winfo_height()}")

    # ---------- 界面 ----------
    def _build_style(self):
        style = ttk.Style(self.root)
        style.theme_use("clam")
        style.configure("TFrame", background=BG)
        style.configure("Card.TFrame", background=CARD, relief="solid", borderwidth=1,
                        bordercolor=BORDER, lightcolor=BORDER, darkcolor=BORDER)
        style.configure("Inner.TFrame", background=CARD)  # 卡片内部的无边框容器
        style.configure("TLabel", background=BG, foreground=TEXT, font=FONT)
        style.configure("Muted.TLabel", background=BG, foreground=MUTED, font=FONT)
        style.configure("Title.TLabel", background=BG, foreground=TEXT, font=FONT_TITLE)
        style.configure("Card.TLabel", background=CARD, foreground=TEXT, font=FONT)
        style.configure("Section.Card.TLabel", background=CARD, foreground=TEXT, font=FONT_BOLD)
        style.configure("Muted.Card.TLabel", background=CARD, foreground=MUTED, font=FONT)
        style.configure("TRadiobutton", background=CARD, foreground=TEXT, font=FONT, focuscolor=CARD)
        style.map("TRadiobutton", background=[("active", CARD)], foreground=[("disabled", "#9ca3af")])
        style.configure("TCheckbutton", background=CARD, foreground=TEXT, font=FONT, focuscolor=CARD)
        style.map("TCheckbutton", background=[("active", CARD)], foreground=[("disabled", "#9ca3af")])
        self._build_indicators(style)
        style.configure("TCombobox", fieldbackground=CARD, background=CARD, foreground=TEXT,
                        font=FONT, arrowcolor=MUTED, bordercolor=BORDER, lightcolor=CARD,
                        darkcolor=CARD, padding=6, arrowsize=14)
        style.map("TCombobox",
                  fieldbackground=[("readonly", CARD), ("disabled", "#f3f4f6")],
                  foreground=[("readonly", TEXT), ("disabled", "#9ca3af")],
                  bordercolor=[("focus", ACCENT)],
                  arrowcolor=[("disabled", "#9ca3af")])
        style.configure("TEntry", fieldbackground=CARD, foreground=TEXT, font=FONT,
                        bordercolor=BORDER, lightcolor=CARD, darkcolor=CARD, padding=6)
        style.map("TEntry", bordercolor=[("focus", ACCENT)])
        style.configure("TButton", font=FONT, padding=(14, 7), width=0,  # clam 默认要求按钮至少 11 个字符宽
                        background="#e5e7eb", foreground=TEXT, bordercolor="#e5e7eb",
                        lightcolor="#e5e7eb", darkcolor="#e5e7eb", focuscolor="#e5e7eb")
        style.map("TButton",
                  background=[("disabled", "#f3f4f6"), ("active", "#d1d5db")],
                  foreground=[("disabled", "#9ca3af")],
                  bordercolor=[("disabled", "#f3f4f6"), ("active", "#d1d5db")],
                  lightcolor=[("disabled", "#f3f4f6"), ("active", "#d1d5db")],
                  darkcolor=[("disabled", "#f3f4f6"), ("active", "#d1d5db")])
        style.configure("Accent.TButton", font=FONT_BOLD, padding=(20, 8), background=ACCENT,
                        foreground="white", bordercolor=ACCENT, lightcolor=ACCENT,
                        darkcolor=ACCENT, focuscolor=ACCENT)
        style.map("Accent.TButton",
                  background=[("disabled", "#93c5fd"), ("active", ACCENT_DARK)],
                  bordercolor=[("disabled", "#93c5fd"), ("active", ACCENT_DARK)],
                  lightcolor=[("disabled", "#93c5fd"), ("active", ACCENT_DARK)],
                  darkcolor=[("disabled", "#93c5fd"), ("active", ACCENT_DARK)])
        style.configure("TProgressbar", troughcolor="#e5e7eb", background=ACCENT,
                        bordercolor="#e5e7eb", lightcolor=ACCENT, darkcolor=ACCENT, thickness=12)
        self.root.option_add("*TCombobox*Listbox.background", CARD)
        self.root.option_add("*TCombobox*Listbox.foreground", TEXT)
        self.root.option_add("*TCombobox*Listbox.font", FONT)
        self.root.option_add("*TCombobox*Listbox.selectBackground", ACCENT)
        self.root.option_add("*TCombobox*Listbox.selectForeground", "white")
        self.root.option_add("*TCombobox*Listbox.relief", "flat")

    def _build_indicators(self, style):
        """clam 自带的单选/复选指示器不好看，换成自绘的"""
        self._icons = []  # 保持引用，否则图片会被回收
        for kind, draw, cls in (("radio", _radio_icon, "TRadiobutton"), ("check", _check_icon, "TCheckbutton")):
            off_img, on_img = _make_icon(16, draw("#9ca3af", False)), _make_icon(16, draw(ACCENT, True))
            self._icons += [off_img, on_img]
            style.element_create("Card." + kind, "image", off_img, ("selected", on_img))
            style.layout("Card." + cls, [(cls + ".padding", {"sticky": "nswe", "children": [
                ("Card." + kind, {"side": "left", "sticky": ""}),
                (cls + ".focus", {"side": "left", "sticky": "w", "children": [
                    (cls + ".label", {"sticky": "nswe"})]})]})])

    def _card(self, parent, row):
        """在 outer 的第 row 行放一张白色卡片"""
        card = ttk.Frame(parent, style="Card.TFrame", padding=(14, 12, 14, 12))
        card.grid(row=row, column=0, sticky="ew", pady=(0, 12))
        card.columnconfigure(0, weight=1)
        return card

    def _text(self, widget, key):
        """登记控件显示的文案，之后统一刷新"""
        self._texts.append((widget, key))
        return widget

    def _combo(self, parent, var, kind, width, default):
        combo = ttk.Combobox(parent, textvariable=var, state="readonly", width=width)
        self._combos.append((kind, combo, var, default))
        return combo

    def _build_ui(self):
        self.root.geometry("800x800")
        self.root.minsize(700, 680)
        self.root.configure(bg=BG)

        outer = ttk.Frame(self.root, padding=(20, 14, 20, 16))
        outer.pack(fill="both", expand=True)
        outer.columnconfigure(0, weight=1)
        outer.rowconfigure(7, weight=1)  # 日志卡片吸收多余高度

        # 标题
        header = ttk.Frame(outer)
        header.grid(row=0, column=0, sticky="ew", pady=(0, 12))
        header.columnconfigure(0, weight=1)
        self._text(ttk.Label(header, style="Title.TLabel"), APP_TITLE_KEY).grid(row=0, column=0, sticky="w")
        self.lang_var = tk.StringVar()
        self.lang_combo = self._combo(header, self.lang_var, "lang", 11, "auto")
        self.lang_combo.grid(row=0, column=1, sticky="e")
        self.lang_combo.bind("<<ComboboxSelected>>", self.on_lang_change)
        self._text(ttk.Label(header, style="Muted.TLabel"), "gui.subtitle").grid(row=1, column=0, sticky="w")
        self.ff_label = ttk.Label(header, style="Muted.TLabel")
        self.ff_label.grid(row=1, column=1, sticky="e")

        # 网址
        url_card = self._card(outer, 1)
        url_card.columnconfigure(1, weight=1)
        self._text(ttk.Label(url_card, style="Section.Card.TLabel"), "gui.urls").grid(row=0, column=0, sticky="w")
        self._text(ttk.Label(url_card, style="Muted.Card.TLabel"), "gui.urls_hint").grid(
            row=0, column=1, sticky="w", padx=(10, 0))
        self._text(ttk.Button(url_card, command=self.paste_clipboard), "act.paste").grid(row=0, column=2, sticky="e")
        self.url_text = self._make_text(url_card, height=3)
        self.url_text.grid(row=1, column=0, columnspan=3, sticky="ew", pady=(8, 0))

        # 选项
        opt = self._card(outer, 2)
        self._opt = opt
        opt.columnconfigure(3, weight=1)
        self.mode_var = tk.StringVar(value="video")
        self._text(ttk.Label(opt, style="Section.Card.TLabel"), "opt.mode").grid(row=0, column=0, sticky="w", padx=(0, 12))
        modes = ttk.Frame(opt, style="Inner.TFrame")
        modes.grid(row=0, column=1, sticky="w")
        self.mode_btns = []
        for value, key, padx in (("video", "opt.video", 0), ("audio", "opt.audio", 14)):
            btn = ttk.Radiobutton(modes, style="Card.TRadiobutton", variable=self.mode_var,
                                  value=value, command=self._on_mode_change)
            btn.pack(side="left", padx=(padx, 0))
            self.mode_btns.append(btn)
            self._text(btn, key)

        self.quality_var = tk.StringVar()
        self.quality_combo = self._combo(opt, self.quality_var, "quality", 14, "1080")
        self.fmt_var = tk.StringVar()
        self.fmt_combo = self._combo(opt, self.fmt_var, "fmt", 14, "mp3")
        self.bitrate_var = tk.StringVar()
        self.bitrate_combo = self._combo(opt, self.bitrate_var, "bitrate", 6, "192")

        self._text(ttk.Label(opt, style="Section.Card.TLabel"), "gui.save_to").grid(
            row=1, column=0, sticky="w", padx=(0, 12), pady=(10, 0))
        self.dir_var = tk.StringVar()
        self.dir_entry = ttk.Entry(opt, textvariable=self.dir_var)
        self.dir_entry.grid(row=1, column=1, columnspan=3, sticky="ew", pady=(10, 0))
        self._text(ttk.Button(opt, command=self.choose_dir), "gui.browse").grid(
            row=1, column=4, sticky="e", padx=(10, 0), pady=(10, 0))

        self._text(ttk.Label(opt, style="Section.Card.TLabel"), "opt.browser").grid(
            row=2, column=0, sticky="w", padx=(0, 12), pady=(10, 0))
        self.browser_var = tk.StringVar()
        self.browser_combo = self._combo(opt, self.browser_var, "browser", 14, "none")
        self.browser_combo.grid(row=2, column=1, sticky="w", pady=(10, 0))
        self.playlist_var = tk.BooleanVar(value=False)
        self.open_var = tk.BooleanVar(value=True)
        self.check_btns = []
        for col, var, key in ((2, self.playlist_var, "opt.playlist"), (3, self.open_var, "gui.open_after")):
            btn = ttk.Checkbutton(opt, text="", style="Card.TCheckbutton", variable=var)
            btn.grid(row=2, column=col, sticky="w", padx=(18, 0), pady=(10, 0))
            self.check_btns.append(btn)
            self._text(btn, key)

        # 操作栏
        bar = ttk.Frame(outer)
        bar.grid(row=3, column=0, sticky="ew", pady=(2, 12))
        self.start_btn = self._text(ttk.Button(bar, style="Accent.TButton", command=self.start_download), "act.start")
        self.start_btn.pack(side="left")
        self.cancel_btn = self._text(ttk.Button(bar, command=self.cancel_download, state="disabled"), "act.cancel")
        self.cancel_btn.pack(side="left", padx=(10, 0))
        self._text(ttk.Button(bar, command=self.clear_all), "gui.clear").pack(side="left", padx=(10, 0))
        self._text(ttk.Button(bar, command=self.open_dir), "gui.open_folder").pack(side="right")

        # 进度：标题一行、数字一行，长标题不会和数字挤在一起
        self.progress = ttk.Progressbar(outer, mode="determinate", maximum=100)
        self.progress.grid(row=4, column=0, sticky="ew")
        self.status_var = tk.StringVar()
        ttk.Label(outer, textvariable=self.status_var, style="TLabel", font=FONT_BOLD).grid(
            row=5, column=0, sticky="ew", pady=(8, 0))
        self.detail_var = tk.StringVar()
        ttk.Label(outer, textvariable=self.detail_var, style="Muted.TLabel").grid(
            row=6, column=0, sticky="w", pady=(2, 12))

        # 日志
        log_card = self._card(outer, 7)
        log_card.rowconfigure(1, weight=1)
        log_head = ttk.Frame(log_card, style="Inner.TFrame")
        log_head.grid(row=0, column=0, sticky="ew")
        self._text(ttk.Label(log_head, style="Section.Card.TLabel"), "gui.log").pack(side="left")
        self._text(ttk.Button(log_head, command=self.clear_log), "gui.clear_log").pack(side="right")
        log_body = ttk.Frame(log_card, style="Inner.TFrame")
        log_body.grid(row=1, column=0, sticky="nsew", pady=(8, 0))
        self.log_text = self._make_text(log_body, height=8, mono=True, state="disabled", bg="#fafafa")
        scroll = ttk.Scrollbar(log_body, orient="vertical", command=self.log_text.yview)
        self.log_text.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.log_text.pack(side="left", fill="both", expand=True)
        for tag, color in (("info", TEXT), ("ok", OK), ("warn", WARN), ("error", ERROR), ("dim", MUTED)):
            self.log_text.tag_configure(tag, foreground=color)

    def _make_text(self, parent, *, height, mono=False, state="normal", bg=CARD):
        # width 只是布局时的基准宽度，实际会随窗口拉伸；默认的 80 列会让窗口显得比需要的宽
        return tk.Text(parent, width=40, height=height, font=FONT_MONO if mono else FONT, bg=bg, fg=TEXT,
                       insertbackground=TEXT, relief="flat", bd=0, highlightthickness=1,
                       highlightbackground=BORDER, highlightcolor=ACCENT, wrap="word",
                       padx=8, pady=6, state=state, spacing1=1, spacing3=1)

    def _update_ffmpeg_badge(self):
        key = "env.ffmpeg_ok" if self.ffmpeg else "env.ffmpeg_missing"
        self.ff_label.config(text=self.t(key), foreground=OK if self.ffmpeg else WARN)

    def _apply_settings(self):
        opts = normalize_options(self.settings)
        self.dir_var.set(self.settings.get("dir") or str(default_download_dir()))
        self.mode_var.set(opts["mode"])
        self._fill_combo(self.quality_combo, self.quality_var, "quality", opts["quality"])
        self._fill_combo(self.fmt_combo, self.fmt_var, "fmt", opts["fmt"])
        self._fill_combo(self.bitrate_combo, self.bitrate_var, "bitrate", opts["bitrate"])
        self._fill_combo(self.browser_combo, self.browser_var, "browser", opts["browser"] or "none")
        setting = self.settings.get("lang", "auto")
        self._fill_combo(self.lang_combo, self.lang_var, "lang", setting if setting in ("auto", *LANGS) else "auto")
        for key, var in (("playlist", self.playlist_var), ("open", self.open_var)):
            if isinstance(self.settings.get(key), bool):
                var.set(self.settings[key])

    def _current_options(self):
        browser = self._combo_id(self.browser_var, "browser", "none")
        return {
            "mode": self.mode_var.get(),
            "quality": self._combo_id(self.quality_var, "quality", "1080"),
            "fmt": self._combo_id(self.fmt_var, "fmt", "mp3"),
            "bitrate": self._combo_id(self.bitrate_var, "bitrate", "192"),
            "browser": None if browser == "none" else browser,
            "playlist": self.playlist_var.get(),
        }

    def _save_settings(self):
        save_settings({
            **self._current_options(),
            "lang": self._combo_id(self.lang_var, "lang", "auto"),
            "dir": self.dir_var.get().strip(),
            "open": self.open_var.get(),
        })

    def _on_mode_change(self):
        """画质下拉框和音频格式下拉框占同一个位置，按模式切换显示"""
        self.quality_combo.grid_remove()
        self.fmt_combo.grid_remove()
        self.bitrate_combo.grid_remove()
        if self.mode_var.get() == "audio":
            self.fmt_combo.grid(row=0, column=2, sticky="w", padx=(18, 0))
            self.bitrate_combo.grid(row=0, column=3, sticky="w", padx=(8, 0))
        else:
            self.quality_combo.grid(row=0, column=2, sticky="w", padx=(18, 0))

    # ---------- 简单操作 ----------
    def paste_clipboard(self):
        try:
            text = self.root.clipboard_get()
        except tk.TclError:
            return
        self.url_text.insert("end", text.strip() + "\n")
        self.url_text.see("end")

    def choose_dir(self):
        d = filedialog.askdirectory(initialdir=self.dir_var.get() or None, title=self.t("gui.need_dir"))
        if d:
            self.dir_var.set(os.path.normpath(d))

    def open_dir(self):
        d = self.dir_var.get().strip()
        if d and os.path.isdir(d):
            open_folder(d)

    def clear_log(self):
        self.log_text.config(state="normal")
        self.log_text.delete("1.0", "end")
        self.log_text.config(state="disabled")

    def clear_all(self):
        if self._busy():
            return
        self.url_text.delete("1.0", "end")
        self.clear_log()
        self.progress["value"] = 0
        self._set_status(self.t("gui.ready"), "gui.ready")
        self.detail_var.set("")

    def _log(self, msg, tag="info"):
        widget = self.log_text
        widget.config(state="normal")
        widget.insert("end", time.strftime("%H:%M:%S "), "dim")
        widget.insert("end", msg + "\n", tag)
        widget.see("end")
        widget.config(state="disabled")

    def _set_status(self, text, key=None):
        self.status_var.set(text)
        self._status_key = key

    # ---------- 下载 ----------
    def _busy(self):
        return bool(self.worker and self.worker.is_alive())

    def start_download(self):
        if self._busy():
            return
        urls = extract_urls(self.url_text.get("1.0", "end"))
        if not urls:
            messagebox.showwarning(self.t(APP_TITLE_KEY), self.t("gui.need_url"))
            return
        out_dir = self.dir_var.get().strip()
        if not out_dir:
            messagebox.showwarning(self.t(APP_TITLE_KEY), self.t("gui.need_dir"))
            return
        try:
            os.makedirs(out_dir, exist_ok=True)
        except OSError as e:
            messagebox.showerror(self.t(APP_TITLE_KEY), self.t("gui.cannot_create_dir", err=e))
            return
        options = self._current_options()
        if options["mode"] == "audio" and not self.ffmpeg:
            messagebox.showerror(self.t(APP_TITLE_KEY), self.t("gui.need_ffmpeg"))
            return

        self.clear_log()
        self._save_settings()
        self._log(self.t("gui.task_line", n=len(urls), mode=self.t("opt." + options["mode"]), dir=out_dir), "dim")
        self.cancel_flag.clear()
        self._set_busy(True)
        self._set_indeterminate(True)
        self._set_status(self.t("gui.preparing"), "gui.preparing")
        self.detail_var.set("")
        self.worker = threading.Thread(target=self._worker, args=(urls, options, out_dir), daemon=True)
        self.worker.start()

    def cancel_download(self):
        if self._busy():
            self.cancel_flag.set()
            self._set_status(self.t("gui.cancelling"), "gui.cancelling")

    def on_close(self):
        if self._busy():
            if not messagebox.askyesno(self.t(APP_TITLE_KEY), self.t("gui.confirm_exit")):
                return
            self.cancel_flag.set()
        self._save_settings()
        self.root.destroy()

    def _worker(self, urls, options, out_dir):
        ok = fail = 0
        cancelled = False
        opts = build_opts(out_dir, ffmpeg=self.ffmpeg, hooks=(self._progress_hook, self._pp_hook, QueueLogger(self.q)),
                          **options)
        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                for i, url in enumerate(urls, 1):
                    if self.cancel_flag.is_set():
                        cancelled = True
                        break
                    self._task_files.clear()
                    self.q.put(("task_start", (i, len(urls), url)))
                    try:
                        ret = ydl.download([url])
                    except DownloadCancelled:
                        ret = None
                    except Exception as e:  # cookie 读取失败等少数错误不会被 ignoreerrors 吞掉
                        ret = 1
                        self.q.put(("error", str(e)))
                    if ret is None or self.cancel_flag.is_set():
                        cancelled = True
                        self.q.put(("task_end", (i, url, None, None)))
                        break
                    self.q.put(("task_end", (i, url, ret == 0, list(self._task_files))))
                    if ret == 0:
                        ok += 1
                    else:
                        fail += 1
        except Exception as e:
            self.q.put(("fatal", f"{type(e).__name__}: {e}"))
            return
        self.q.put(("all_done", (ok, fail, cancelled)))

    def _progress_hook(self, d):
        if self.cancel_flag.is_set():
            raise DownloadCancelled("user cancelled")
        info = d.get("info_dict") or {}
        if d.get("status") == "downloading":
            total = d.get("total_bytes") or d.get("total_bytes_estimate")
            done = d.get("downloaded_bytes") or 0
            frag_total = d.get("fragment_count") or d.get("fragment_total") or 0
            frag_idx = d.get("fragment_index") or 0
            if total:
                pct = min(100.0, done * 100.0 / total)
            elif frag_total:
                pct = min(100.0, frag_idx * 100.0 / frag_total)
            else:
                pct = None
            self.q.put(("progress", {
                "title": info.get("title") or self.t("progress.resolve"),
                "pl": (info.get("playlist_index"), info.get("n_entries")),
                "part": self._stream_label(info),
                "pct": pct, "done": done, "total": total,
                "speed": d.get("speed"), "eta": d.get("eta"),
            }))
        elif d.get("status") == "finished":
            self.q.put(("part_done", None))

    @staticmethod
    def _stream_label(info):
        v, a = info.get("vcodec"), info.get("acodec")
        if v == "none" and a != "none":
            return "audio"
        if a == "none" and v != "none":
            return "video"
        return ""

    def _pp_hook(self, d):
        if self.cancel_flag.is_set():
            raise DownloadCancelled("user cancelled")
        if d.get("status") == "started":
            key = {
                "Merger": "pp.merger",
                "ExtractAudio": "pp.extract",
                "MoveFiles": "pp.move",
            }.get(d.get("postprocessor"), "pp.other")
            self.q.put(("pp", key))
        elif d.get("status") == "finished":
            fp = (d.get("info_dict") or {}).get("filepath")
            if fp and fp not in self._task_files:
                self._task_files.append(fp)

    # ---------- 后台线程 → 界面 ----------
    def _set_busy(self, busy):
        state = "disabled" if busy else "normal"
        self.start_btn.config(state=state)
        self.cancel_btn.config(state="normal" if busy else "disabled")
        for _, combo, _, _ in self._combos:
            combo.config(state="disabled" if busy else "readonly")
        for w in (self.dir_entry, *self.mode_btns, *self.check_btns):
            w.config(state=state)

    def _set_indeterminate(self, on):
        self._indeterminate = on
        if on:
            self.progress.config(mode="indeterminate")
            self.progress.start(12)
        else:
            self.progress.stop()
            self.progress.config(mode="determinate")

    def _poll_queue(self):
        latest = None
        try:
            while True:
                kind, payload = self.q.get_nowait()
                if kind == "progress":  # 只渲染最新的一条，避免积压
                    latest = payload
                    continue
                if latest is not None:
                    self._show_progress(latest)
                    latest = None
                self._handle(kind, payload)
        except queue.Empty:
            pass
        if latest is not None:
            self._show_progress(latest)
        self.root.after(100, self._poll_queue)

    def _show_progress(self, p):
        if self._indeterminate:
            self._set_indeterminate(False)
        self._cur_title = p["title"]
        pl_idx, pl_n = p["pl"]
        prefix = self.t("progress.index", i=pl_idx, n=pl_n) + " " if pl_idx and pl_n else ""
        part = self.t("gui.with_stream", stream=self.t("stream." + p["part"])) if p["part"] else ""
        self._set_status(prefix + self.t("progress.download", title=p["title"]) + part)
        bits = []
        if p["pct"] is not None:
            self.progress["value"] = p["pct"]
            bits.append(f"{p['pct']:.1f}%")
            if p["total"]:
                bits.append(f"{human_size(p['done'])} / {human_size(p['total'])}")
        else:  # 实时流或总大小未知
            self._set_indeterminate(True)
        if not p["total"] or p["pct"] is None:
            bits.append(human_size(p["done"]))
        if p["speed"]:
            bits.append(f"{human_size(p['speed'])}/s")
        if p["eta"] is not None:
            bits.append(self.t("time.left", time=human_time(p["eta"])))
        self.detail_var.set("  ·  ".join(b for b in bits if b))

    def _handle(self, kind, p):
        if kind == "task_start":
            i, n, url = p
            self._set_indeterminate(True)
            self._set_status(self.t("gui.parsing", i=i, n=n, url=url))
            self.detail_var.set("")
        elif kind == "part_done":
            self.detail_var.set(self.t("progress.part_done"))
        elif kind == "pp":
            self._set_status(f"{self._cur_title} · {self.t(p)}")
        elif kind == "task_end":
            i, url, ok, files = p
            if ok is True:
                self._log(self.t("gui.task_done", i=i, url=url), "ok")
                for fp in files:
                    self._log(f"      └ {os.path.basename(fp)}", "dim")
            elif ok is False:
                self._log(self.t("gui.task_failed", i=i, url=url), "error")
            else:
                self._log(self.t("gui.task_cancelled", i=i, url=url), "warn")
        elif kind == "warn":
            self._log(self.t("gui.warn", msg=p), "warn")
        elif kind == "error":
            self._log(self.t("gui.err", msg=p), "error")
        elif kind == "all_done":
            ok, fail, cancelled = p
            self._set_busy(False)
            self._set_indeterminate(False)
            self.progress["value"] = 0
            self.detail_var.set("")
            summary = "gui.summary_cancelled" if cancelled else "gui.summary"
            self._log(self.t(summary, ok=ok, fail=fail), "warn" if (fail or cancelled) else "ok")
            if cancelled:
                self._set_status(self.t("state.cancelled"), "state.cancelled")
            else:
                key = "gui.all_done" if not fail else "gui.partial_done"
                self._set_status(self.t(key), key)
                out_dir = self.dir_var.get().strip()
                if ok and self.open_var.get() and os.path.isdir(out_dir):
                    open_folder(out_dir)
        elif kind == "fatal":
            self._set_busy(False)
            self._set_indeterminate(False)
            self._set_status(self.t("gui.error_state"), "gui.error_state")
            self._log(self.t("gui.fatal", msg=p), "error")
            messagebox.showerror(self.t(APP_TITLE_KEY), p)


def _enable_dpi_awareness():
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass


def main():
    _enable_dpi_awareness()
    root = tk.Tk()
    DownloaderApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
