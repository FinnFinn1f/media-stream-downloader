# -*- coding: utf-8 -*-
"""流媒体下载器 —— 基于 yt-dlp 的图形界面。

输入网址即可下载视频或音频，
支持 YouTube、Bilibili、Twitter/X、Vimeo 等 1000+ 网站。
"""
import os
import re
import sys
import json
import time
import queue
import shutil
import subprocess
import threading
from pathlib import Path

import tkinter as tk
from tkinter import ttk, filedialog, messagebox

try:
    import yt_dlp
    from yt_dlp.utils import DownloadCancelled
except ImportError:
    sys.exit("缺少 yt-dlp，请先运行:  pip install yt-dlp")

APP_TITLE = "流媒体下载器"
SETTINGS_FILE = Path.home() / ".media_downloader_settings.json"

# (显示名, 最大高度; 0 表示不限)
QUALITY_OPTIONS = [
    ("最佳质量", 0),
    ("1080p 及以下", 1080),
    ("720p 及以下", 720),
    ("480p 及以下", 480),
]
# (显示名, 编码名)
AUDIO_FORMATS = [
    ("MP3（最通用）", "mp3"),
    ("M4A（AAC）", "m4a"),
    ("OPUS（体积小）", "opus"),
    ("FLAC（无损）", "flac"),
    ("WAV（无压缩）", "wav"),
]
AUDIO_BITRATES = ["320", "256", "192", "128"]
# (显示名, yt-dlp cookiesfrombrowser 值)
BROWSER_OPTIONS = [
    ("不使用", None),
    ("Chrome", "chrome"),
    ("Edge", "edge"),
    ("Firefox", "firefox"),
    ("Brave", "brave"),
]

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
# 界面字体：Windows 用微软雅黑 / Consolas，macOS 用苹方 / Menlo
UI_FONT = "PingFang SC" if sys.platform == "darwin" else "Microsoft YaHei UI"
MONO_FONT = "Menlo" if sys.platform == "darwin" else "Consolas"
FONT = (UI_FONT, 10)
FONT_BOLD = (UI_FONT, 10, "bold")
FONT_TITLE = (UI_FONT, 15, "bold")
FONT_MONO = (MONO_FONT, 9)


def human_size(n):
    if n is None:
        return ""
    n = float(n)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return f"{n:,.0f} {unit}" if unit == "B" else f"{n:,.1f} {unit}"
        n /= 1024


def human_time(sec):
    if sec is None:
        return ""
    sec = int(sec)
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


def _ffmpeg_candidates():
    found = shutil.which("ffmpeg")
    if found:
        yield found
    py_dir = Path(sys.executable).parent
    for c in (py_dir / "Scripts" / "ffmpeg.exe",
              py_dir / "ffmpeg.exe",
              py_dir / "Library" / "bin" / "ffmpeg.exe",
              Path.home() / "scoop" / "shims" / "ffmpeg.exe",
              Path("C:/ffmpeg/bin/ffmpeg.exe"),
              Path("C:/Program Files/ffmpeg/bin/ffmpeg.exe")):
        if c.exists():
            yield str(c)
    try:
        import imageio_ffmpeg
        yield imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        pass


def _ffmpeg_is_modern(exe):
    """ffmpeg 4.0（libavformat 58）及以上才能处理 HEVC / AV1 等现代编码"""
    try:
        out = subprocess.run(
            [exe, "-version"], capture_output=True, text=True, timeout=15,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        ).stdout
    except (OSError, subprocess.SubprocessError):
        return False
    m = re.search(r"libavformat\s+(\d+)", out)
    return bool(m) and int(m.group(1)) >= 58


def find_ffmpeg():
    """依次检查 PATH、常见位置和 imageio-ffmpeg，取第一个够新的 ffmpeg；过旧的版本宁可不用"""
    for exe in _ffmpeg_candidates():
        if _ffmpeg_is_modern(exe):
            return exe
    return None


def open_folder(path):
    try:
        if sys.platform == "win32":
            os.startfile(path)
        elif sys.platform == "darwin":
            subprocess.Popen(["open", path])
        else:
            subprocess.Popen(["xdg-open", path])
    except OSError:
        pass


URL_RE = re.compile(r"https?://[^\s<>\"']+")


def extract_urls(text):
    """从输入文本中提取所有网址（允许直接粘贴带链接的文字）"""
    seen, urls = set(), []
    for u in URL_RE.findall(text):
        u = u.rstrip(".,;:!?)]}'\"")
        if u not in seen:
            seen.add(u)
            urls.append(u)
    return urls


def load_settings():
    try:
        with open(SETTINGS_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save_settings(data):
    try:
        with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    except OSError:
        pass


def _valid(value, options, default):
    names = [o[0] if isinstance(o, tuple) else o for o in options]
    return value if value in names else default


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


def build_opts(out_dir, *, mode, quality, fmt_name, bitrate, browser, playlist, ffmpeg, hooks):
    """根据界面选项生成 yt-dlp 参数；hooks 为 (progress_hook, pp_hook, logger)。"""
    progress_hook, pp_hook, logger = hooks
    max_h = dict(QUALITY_OPTIONS)[quality]
    codec = dict(AUDIO_FORMATS)[fmt_name]
    has_ff = bool(ffmpeg)

    limit = f"[height<={max_h}]" if max_h else ""
    if mode == "audio":
        fmt = "bestaudio/best"
    elif has_ff:
        # 优先 H.264 + AAC（播放器兼容性最好），没有时再退回其他编码
        fmt = (f"bestvideo[vcodec^=avc1]{limit}+(bestaudio[acodec^=mp4a]/bestaudio)"
               f"/bestvideo{limit}+bestaudio/best{limit}")
    else:  # 没有 ffmpeg 就无法合并音视频，只能选自带音轨的单文件
        fmt = f"best[vcodec^=avc1][acodec!=none]{limit}/best[vcodec!=none][acodec!=none]{limit}"

    # 非播放列表的链接即使勾了"下载整个播放列表"，也直接落在保存目录下
    outtmpl = os.path.join(
        out_dir,
        "%(playlist_title&{}|)s",
        "%(playlist_autonumber&{:03d} - |)s%(title).120B.%(ext)s",
    ) if playlist else os.path.join(out_dir, "%(title).120B.%(ext)s")

    opts = {
        "outtmpl": outtmpl,
        "format": fmt,
        "noplaylist": not playlist,
        "quiet": True,
        "noprogress": True,
        "logger": logger,
        "progress_hooks": [progress_hook],
        "postprocessor_hooks": [pp_hook],
        "retries": 10,
        "fragment_retries": 10,
        "concurrent_fragment_downloads": 8,
        "socket_timeout": 30,
        "ignoreerrors": True,
        "overwrites": False,  # 已下载好的文件不重复下载
        "merge_output_format": "mp4",
        "trim_file_name": 180,
        "restrictfilenames": False,
        "windowsfilenames": True,
    }
    if has_ff:
        opts["ffmpeg_location"] = ffmpeg
    if mode == "audio":
        pp = {"key": "FFmpegExtractAudio", "preferredcodec": codec}
        if codec in ("mp3", "m4a", "opus"):
            pp["preferredquality"] = bitrate
        opts["postprocessors"] = [pp]
    browser_id = dict(BROWSER_OPTIONS)[browser]
    if browser_id:
        opts["cookiesfrombrowser"] = (browser_id,)
    return opts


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
        self._build_style()
        self._build_ui()
        self._apply_settings()
        self._on_mode_change()
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)
        self.root.after(100, self._poll_queue)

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

    def _build_ui(self):
        self.root.title(APP_TITLE)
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
        ttk.Label(header, text="流媒体下载器", style="Title.TLabel").grid(row=0, column=0, sticky="w")
        self.ff_label = ttk.Label(header, style="Muted.TLabel")
        self.ff_label.grid(row=0, column=1, sticky="e")
        ttk.Label(header, text="支持 YouTube、Bilibili、X 等 1000+ 网站 · 请仅下载您有权保存的内容",
                  style="Muted.TLabel").grid(row=1, column=0, columnspan=2, sticky="w")

        # 网址
        url_card = self._card(outer, 1)
        url_card.columnconfigure(1, weight=1)
        ttk.Label(url_card, text="网址", style="Section.Card.TLabel").grid(row=0, column=0, sticky="w")
        ttk.Label(url_card, text="每行一个；也可以直接粘贴带链接的文字",
                  style="Muted.Card.TLabel").grid(row=0, column=1, sticky="w", padx=(10, 0))
        ttk.Button(url_card, text="粘贴", command=self.paste_clipboard).grid(row=0, column=2, sticky="e")
        self.url_text = self._make_text(url_card, height=3)
        self.url_text.grid(row=1, column=0, columnspan=3, sticky="ew", pady=(8, 0))

        # 选项
        opt = self._card(outer, 2)
        opt.columnconfigure(3, weight=1)
        self.mode_var = tk.StringVar(value="video")
        ttk.Label(opt, text="下载内容", style="Section.Card.TLabel").grid(row=0, column=0, sticky="w", padx=(0, 12))
        modes = ttk.Frame(opt, style="Inner.TFrame")
        modes.grid(row=0, column=1, sticky="w")
        self.mode_btns = []
        for text, value, padx in (("视频", "video", 0), ("音频", "audio", 14)):
            btn = ttk.Radiobutton(modes, text=text, style="Card.TRadiobutton",
                                  variable=self.mode_var, value=value, command=self._on_mode_change)
            btn.pack(side="left", padx=(padx, 0))
            self.mode_btns.append(btn)

        self.quality_var = tk.StringVar()
        self.quality_combo = ttk.Combobox(opt, textvariable=self.quality_var,
                                          values=[q[0] for q in QUALITY_OPTIONS], state="readonly", width=14)
        self.fmt_var = tk.StringVar()
        self.fmt_combo = ttk.Combobox(opt, textvariable=self.fmt_var,
                                      values=[f[0] for f in AUDIO_FORMATS], state="readonly", width=14)
        self.bitrate_var = tk.StringVar()
        self.bitrate_combo = ttk.Combobox(opt, textvariable=self.bitrate_var,
                                          values=AUDIO_BITRATES, state="readonly", width=6)

        ttk.Label(opt, text="保存到", style="Section.Card.TLabel").grid(row=1, column=0, sticky="w", padx=(0, 12), pady=(10, 0))
        self.dir_var = tk.StringVar()
        self.dir_entry = ttk.Entry(opt, textvariable=self.dir_var)
        self.dir_entry.grid(row=1, column=1, columnspan=3, sticky="ew", pady=(10, 0))
        ttk.Button(opt, text="浏览…", command=self.choose_dir).grid(row=1, column=4, sticky="e", padx=(10, 0), pady=(10, 0))

        ttk.Label(opt, text="登录信息", style="Section.Card.TLabel").grid(row=2, column=0, sticky="w", padx=(0, 12), pady=(10, 0))
        self.browser_var = tk.StringVar()
        self.browser_combo = ttk.Combobox(opt, textvariable=self.browser_var,
                                          values=[b[0] for b in BROWSER_OPTIONS], state="readonly", width=14)
        self.browser_combo.grid(row=2, column=1, sticky="w", pady=(10, 0))
        self.playlist_var = tk.BooleanVar(value=False)
        self.open_var = tk.BooleanVar(value=True)
        self.check_btns = []
        for col, text, var in ((2, "下载整个播放列表", self.playlist_var), (3, "完成后打开文件夹", self.open_var)):
            btn = ttk.Checkbutton(opt, text=text, style="Card.TCheckbutton", variable=var)
            btn.grid(row=2, column=col, sticky="w", padx=(18, 0), pady=(10, 0))
            self.check_btns.append(btn)

        # 操作栏
        bar = ttk.Frame(outer)
        bar.grid(row=3, column=0, sticky="ew", pady=(2, 12))
        self.start_btn = ttk.Button(bar, text="开始下载", style="Accent.TButton", command=self.start_download)
        self.start_btn.pack(side="left")
        self.cancel_btn = ttk.Button(bar, text="取消", command=self.cancel_download, state="disabled")
        self.cancel_btn.pack(side="left", padx=(10, 0))
        ttk.Button(bar, text="清空", command=self.clear_all).pack(side="left", padx=(10, 0))
        ttk.Button(bar, text="打开文件夹", command=self.open_dir).pack(side="right")

        # 进度：标题一行、数字一行，长标题不会和数字挤在一起
        self.progress = ttk.Progressbar(outer, mode="determinate", maximum=100)
        self.progress.grid(row=4, column=0, sticky="ew")
        self.status_var = tk.StringVar(value="就绪")
        ttk.Label(outer, textvariable=self.status_var, style="TLabel", font=FONT_BOLD).grid(
            row=5, column=0, sticky="ew", pady=(8, 0))
        self.detail_var = tk.StringVar(value="")
        ttk.Label(outer, textvariable=self.detail_var, style="Muted.TLabel").grid(
            row=6, column=0, sticky="w", pady=(2, 12))

        # 日志
        log_card = self._card(outer, 7)
        log_card.rowconfigure(1, weight=1)
        log_head = ttk.Frame(log_card, style="Inner.TFrame")
        log_head.grid(row=0, column=0, sticky="ew")
        ttk.Label(log_head, text="日志", style="Section.Card.TLabel").pack(side="left")
        ttk.Button(log_head, text="清空日志", command=self.clear_log).pack(side="right")
        log_body = ttk.Frame(log_card, style="Inner.TFrame")
        log_body.grid(row=1, column=0, sticky="nsew", pady=(8, 0))
        self.log_text = self._make_text(log_body, height=8, mono=True, state="disabled", bg="#fafafa")
        scroll = ttk.Scrollbar(log_body, orient="vertical", command=self.log_text.yview)
        self.log_text.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.log_text.pack(side="left", fill="both", expand=True)
        for tag, color in (("info", TEXT), ("ok", OK), ("warn", WARN), ("error", ERROR), ("dim", MUTED)):
            self.log_text.tag_configure(tag, foreground=color)

        self._update_ffmpeg_badge()

    def _make_text(self, parent, *, height, mono=False, state="normal", bg=CARD):
        return tk.Text(parent, height=height, font=FONT_MONO if mono else FONT, bg=bg, fg=TEXT,
                       insertbackground=TEXT, relief="flat", bd=0, highlightthickness=1,
                       highlightbackground=BORDER, highlightcolor=ACCENT, wrap="word",
                       padx=8, pady=6, state=state, spacing1=1, spacing3=1)

    def _update_ffmpeg_badge(self):
        if self.ffmpeg:
            self.ff_label.config(text="ffmpeg 已就绪", foreground=OK)
        else:
            self.ff_label.config(text="未找到可用的 ffmpeg（需要 4.0 及以上）", foreground=WARN)

    def _apply_settings(self):
        s = self.settings
        self.dir_var.set(s.get("dir") or str(Path.home() / "Downloads"))
        self.quality_var.set(_valid(s.get("quality"), QUALITY_OPTIONS, QUALITY_OPTIONS[1][0]))
        self.fmt_var.set(_valid(s.get("fmt"), AUDIO_FORMATS, AUDIO_FORMATS[0][0]))
        self.bitrate_var.set(_valid(s.get("bitrate"), AUDIO_BITRATES, "192"))
        self.browser_var.set(_valid(s.get("browser"), BROWSER_OPTIONS, BROWSER_OPTIONS[0][0]))
        self.mode_var.set(s.get("mode") if s.get("mode") in ("video", "audio") else "video")
        for key, var in (("playlist", self.playlist_var), ("open", self.open_var)):
            if isinstance(s.get(key), bool):
                var.set(s[key])

    def _save_settings(self):
        save_settings({
            "dir": self.dir_var.get().strip(),
            "mode": self.mode_var.get(),
            "quality": self.quality_var.get(),
            "fmt": self.fmt_var.get(),
            "bitrate": self.bitrate_var.get(),
            "browser": self.browser_var.get(),
            "playlist": self.playlist_var.get(),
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
        d = filedialog.askdirectory(initialdir=self.dir_var.get() or None, title="选择保存目录")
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
        self.status_var.set("就绪")
        self.detail_var.set("")

    def _log(self, msg, tag="info"):
        t = self.log_text
        t.config(state="normal")
        t.insert("end", time.strftime("%H:%M:%S "), "dim")
        t.insert("end", msg + "\n", tag)
        t.see("end")
        t.config(state="disabled")

    # ---------- 下载 ----------
    def _busy(self):
        return bool(self.worker and self.worker.is_alive())

    def start_download(self):
        if self._busy():
            return
        urls = extract_urls(self.url_text.get("1.0", "end"))
        if not urls:
            messagebox.showwarning(APP_TITLE, "请先输入至少一个网址")
            return
        out_dir = self.dir_var.get().strip()
        if not out_dir:
            messagebox.showwarning(APP_TITLE, "请选择保存目录")
            return
        try:
            os.makedirs(out_dir, exist_ok=True)
        except OSError as e:
            messagebox.showerror(APP_TITLE, f"无法创建保存目录：\n{e}")
            return
        mode = self.mode_var.get()
        if mode == "audio" and not self.ffmpeg:
            messagebox.showerror(
                APP_TITLE,
                "提取音频需要 ffmpeg 4.0 及以上，当前电脑上没有找到可用版本。\n\n"
                "任选一种方式安装后重新打开本程序：\n\n"
                "  pip install imageio-ffmpeg\n"
                "  winget install ffmpeg")
            return

        self.clear_log()
        self._save_settings()
        self._log(f"共 {len(urls)} 个任务，模式：{'音频' if mode == 'audio' else '视频'}，保存到 {out_dir}", "dim")
        self.cancel_flag.clear()
        self._set_busy(True)
        self._set_indeterminate(True)
        self.status_var.set("正在准备…")
        self.detail_var.set("")
        options = {  # 在主线程里读好选项，再交给工作线程
            "mode": mode,
            "quality": self.quality_var.get(),
            "fmt_name": self.fmt_var.get(),
            "bitrate": self.bitrate_var.get(),
            "browser": self.browser_var.get(),
            "playlist": self.playlist_var.get(),
        }
        self.worker = threading.Thread(target=self._worker, args=(urls, options, out_dir), daemon=True)
        self.worker.start()

    def cancel_download(self):
        if self._busy():
            self.cancel_flag.set()
            self.status_var.set("正在取消…")

    def on_close(self):
        if self._busy():
            if not messagebox.askyesno(APP_TITLE, "正在下载，确定要退出吗？"):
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
                        self.q.put(("task_end", (i, url, None, "已取消")))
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
            raise DownloadCancelled("用户取消")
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
                "title": info.get("title") or "正在获取信息…",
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
            return "音频流"
        if a == "none" and v != "none":
            return "视频流"
        return ""

    def _pp_hook(self, d):
        if self.cancel_flag.is_set():
            raise DownloadCancelled("用户取消")
        if d.get("status") == "started":
            msg = {
                "Merger": "正在合并音视频…",
                "ExtractAudio": "正在提取音频…",
                "MoveFiles": "正在整理文件…",
            }.get(d.get("postprocessor"), "正在后处理…")
            self.q.put(("pp", msg))
        elif d.get("status") == "finished":
            fp = (d.get("info_dict") or {}).get("filepath")
            if fp and fp not in self._task_files:
                self._task_files.append(fp)

    # ---------- 后台线程 → 界面 ----------
    def _set_busy(self, busy):
        state = "disabled" if busy else "normal"
        self.start_btn.config(state=state)
        self.cancel_btn.config(state="normal" if busy else "disabled")
        for w in (self.quality_combo, self.fmt_combo, self.bitrate_combo, self.browser_combo):
            w.config(state="disabled" if busy else "readonly")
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
        prefix = f"[{pl_idx}/{pl_n}] " if pl_idx and pl_n else ""
        part = f"（{p['part']}）" if p["part"] else ""
        self.status_var.set(f"{prefix}正在下载：{p['title']}{part}")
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
            bits.append(f"剩余 {human_time(p['eta'])}")
        self.detail_var.set("  ·  ".join(b for b in bits if b))

    def _handle(self, kind, p):
        if kind == "task_start":
            i, n, url = p
            self._set_indeterminate(True)
            self.status_var.set(f"[{i}/{n}] 正在解析：{url}")
            self.detail_var.set("")
        elif kind == "part_done":
            self.detail_var.set("本段下载完成")
        elif kind == "pp":
            self.status_var.set(f"{self._cur_title} · {p}")
        elif kind == "task_end":
            i, url, ok, extra = p
            if ok is True:
                self._log(f"[{i}] 完成  {url}", "ok")
                for fp in extra:
                    self._log(f"      └ {os.path.basename(fp)}", "dim")
            elif ok is False:
                self._log(f"[{i}] 失败  {url}（原因见上方错误信息）", "error")
            else:
                self._log(f"[{i}] {extra}  {url}", "warn")
        elif kind == "warn":
            self._log(f"警告：{p}", "warn")
        elif kind == "error":
            self._log(f"错误：{p}", "error")
        elif kind == "all_done":
            ok, fail, cancelled = p
            self._set_busy(False)
            self._set_indeterminate(False)
            self.progress["value"] = 0
            self.detail_var.set("")
            self._log(f"结束：成功 {ok}，失败 {fail}" + ("，已取消" if cancelled else ""),
                      "warn" if (fail or cancelled) else "ok")
            if cancelled:
                self.status_var.set("已取消")
            else:
                self.status_var.set("全部完成" if not fail else "完成（有任务失败）")
                if ok and self.open_var.get() and os.path.isdir(self.dir_var.get().strip()):
                    open_folder(self.dir_var.get().strip())
        elif kind == "fatal":
            self._set_busy(False)
            self._set_indeterminate(False)
            self.status_var.set("出错")
            self._log(f"发生错误：{p}", "error")
            messagebox.showerror(APP_TITLE, p)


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
