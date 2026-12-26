# -*- coding: utf-8 -*-
"""中英文文案。桌面界面和网页界面共用同一张表，网页端通过 /api/i18n 取用。

文案里的 {name} 是占位符，由 t() 填充。
"""
import locale
import os
import sys

LANGS = ("zh", "en")

STRINGS = {
    "zh": {
        # 通用
        "app.title": "流媒体下载器",
        "app.tagline": "支持 YouTube、Bilibili、X 等 1000+ 网站",
        "app.rights": "请仅下载您有权保存的内容，并遵守相应网站的服务条款。",
        "app.lang": "语言",
        "app.lang.auto": "跟随系统",
        "act.start": "开始下载",
        "act.cancel": "取消",
        "act.paste": "粘贴",

        # 下载选项
        "opt.mode": "下载内容",
        "opt.video": "视频",
        "opt.audio": "音频",
        "opt.quality": "画质",
        "opt.format": "格式",
        "opt.bitrate": "码率",
        "opt.quality.best": "最佳质量",
        "opt.quality.1080": "1080p 及以下",
        "opt.quality.720": "720p 及以下",
        "opt.quality.480": "480p 及以下",
        "opt.fmt.mp3": "MP3",
        "opt.fmt.m4a": "M4A",
        "opt.fmt.opus": "OPUS",
        "opt.fmt.flac": "FLAC",
        "opt.fmt.wav": "WAV",
        "opt.browser": "登录信息",
        "opt.browser.none": "不使用",
        "opt.browser.chrome": "Chrome",
        "opt.browser.edge": "Edge",
        "opt.browser.firefox": "Firefox",
        "opt.browser.brave": "Brave",
        "opt.browser.hint": "借用该浏览器里已登录的账号，用于需要登录或高清的内容",
        "opt.playlist": "下载整个播放列表",
        "opt.playlist.hint": "播放列表、多 P 视频会按“列表名/001 - 标题”存进单独的文件夹",

        # 任务状态
        "state.queued": "排队中",
        "state.running": "下载中",
        "state.processing": "处理中",
        "state.cancelling": "正在取消…",
        "state.done": "已完成",
        "state.error": "失败",
        "state.cancelled": "已取消",

        # 进度
        "progress.resolve": "正在解析…",
        "progress.download": "正在下载：{title}",
        "progress.part_done": "本段下载完成",
        "progress.index": "[{i}/{n}]",
        "stream.video": "视频流",
        "stream.audio": "音频流",
        "time.left": "剩余 {time}",
        "pp.merger": "正在合并音视频…",
        "pp.extract": "正在提取音频…",
        "pp.move": "正在整理文件…",
        "pp.other": "正在后处理…",

        # 运行环境
        "env.ffmpeg_ok": "ffmpeg 已就绪",
        "env.ffmpeg_missing": "未找到可用的 ffmpeg（需要 4.0 及以上）",
        "env.ffmpeg_missing_long": "没有找到可用的 ffmpeg：无法提取音频，视频只能下载自带音轨的单文件格式。安装方法见 README。",

        # 桌面界面
        "gui.subtitle": "支持 YouTube、Bilibili、X 等 1000+ 网站 · 请仅下载您有权保存的内容",
        "gui.urls": "网址",
        "gui.urls_hint": "每行一个；也可以直接粘贴带链接的文字",
        "gui.save_to": "保存到",
        "gui.browse": "浏览…",
        "gui.open_after": "完成后打开文件夹",
        "gui.clear": "清空",
        "gui.open_folder": "打开文件夹",
        "gui.log": "日志",
        "gui.clear_log": "清空日志",
        "gui.ready": "就绪",
        "gui.preparing": "正在准备…",
        "gui.cancelling": "正在取消…",
        "gui.all_done": "全部完成",
        "gui.partial_done": "完成（有任务失败）",
        "gui.error_state": "出错",
        "gui.task_line": "共 {n} 个任务，模式：{mode}，保存到 {dir}",
        "gui.parsing": "[{i}/{n}] 正在解析：{url}",
        "gui.with_stream": "（{stream}）",
        "gui.task_done": "[{i}] 完成  {url}",
        "gui.task_failed": "[{i}] 失败  {url}（原因见上方错误信息）",
        "gui.task_cancelled": "[{i}] 已取消  {url}",
        "gui.warn": "警告：{msg}",
        "gui.err": "错误：{msg}",
        "gui.summary": "结束：成功 {ok}，失败 {fail}",
        "gui.summary_cancelled": "结束：成功 {ok}，失败 {fail}，已取消",
        "gui.fatal": "发生错误：{msg}",
        "gui.need_url": "请先输入至少一个网址",
        "gui.need_dir": "请选择保存目录",
        "gui.cannot_create_dir": "无法创建保存目录：\n{err}",
        "gui.need_ffmpeg": ("提取音频需要 ffmpeg 4.0 及以上，当前电脑上没有找到可用版本。\n\n"
                            "任选一种方式安装后重新打开本程序：\n\n"
                            "  pip install imageio-ffmpeg\n  winget install ffmpeg"),
        "gui.confirm_exit": "正在下载，确定要退出吗？",

        # 网页界面
        "web.url_placeholder": "粘贴网址，每行一个…",
        "web.subfolder": "子文件夹",
        "web.subfolder_placeholder": "留空则用默认目录",
        "web.browser_label": "登录信息（运行服务的设备）",
        "web.save_to": "保存到：{dir}",
        "web.tasks": "任务",
        "web.no_tasks": "还没有任务。在上面粘贴网址开始下载。",
        "web.clear_finished": "清除已结束",
        "web.files": "已下载的文件",
        "web.no_files": "还没有文件",
        "web.refresh": "刷新",
        "web.save_device": "存到本机",
        "web.remove": "移除记录",
        "web.added": "已添加 {n} 个任务",
        "web.need_url": "请先输入至少一个网址",
        "web.bad_subfolder": "子文件夹不能包含 .. 或盘符",
        "web.server_error": "请求失败：{msg}",
        "web.offline": "连不上下载服务。请确认命令行 / Termux 里的程序正在运行。",
        "web.android_storage": "提示：在 Termux 中运行 termux-setup-storage 并授权后，文件可以直接保存到手机的“下载”目录。",
        "web.lan_note": "同一局域网内的手机、电脑用浏览器打开 {url} 也能使用。",
        "web.token_title": "需要访问码",
        "web.token_hint": "访问码显示在启动服务的命令行窗口里。",
        "web.token_placeholder": "输入访问码",
        "web.token_bad": "访问码不正确",
        "web.connect": "连接",
    },
    "en": {
        # Common
        "app.title": "Media Downloader",
        "app.tagline": "Works with YouTube, Bilibili, X and 1000+ more sites",
        "app.rights": "Only download what you have the right to save, and follow each site's terms of service.",
        "app.lang": "Language",
        "app.lang.auto": "System default",
        "act.start": "Start download",
        "act.cancel": "Cancel",
        "act.paste": "Paste",

        # Download options
        "opt.mode": "Content",
        "opt.video": "Video",
        "opt.audio": "Audio",
        "opt.quality": "Quality",
        "opt.format": "Format",
        "opt.bitrate": "Bitrate",
        "opt.quality.best": "Best quality",
        "opt.quality.1080": "Up to 1080p",
        "opt.quality.720": "Up to 720p",
        "opt.quality.480": "Up to 480p",
        "opt.fmt.mp3": "MP3",
        "opt.fmt.m4a": "M4A",
        "opt.fmt.opus": "OPUS",
        "opt.fmt.flac": "FLAC",
        "opt.fmt.wav": "WAV",
        "opt.browser": "Sign-in",
        "opt.browser.none": "None",
        "opt.browser.chrome": "Chrome",
        "opt.browser.edge": "Edge",
        "opt.browser.firefox": "Firefox",
        "opt.browser.brave": "Brave",
        "opt.browser.hint": "Use the account signed in to this browser for members-only or HD content",
        "opt.playlist": "Download whole playlist",
        "opt.playlist.hint": "Playlists and multi-part videos go into their own folder as \u201cName/001 - Title\u201d",

        # Job states
        "state.queued": "Queued",
        "state.running": "Downloading",
        "state.processing": "Processing",
        "state.cancelling": "Cancelling\u2026",
        "state.done": "Done",
        "state.error": "Failed",
        "state.cancelled": "Cancelled",

        # Progress
        "progress.resolve": "Resolving\u2026",
        "progress.download": "Downloading: {title}",
        "progress.part_done": "Part finished",
        "progress.index": "[{i}/{n}]",
        "stream.video": "video stream",
        "stream.audio": "audio stream",
        "time.left": "{time} left",
        "pp.merger": "Merging video and audio\u2026",
        "pp.extract": "Extracting audio\u2026",
        "pp.move": "Moving files\u2026",
        "pp.other": "Post-processing\u2026",

        # Environment
        "env.ffmpeg_ok": "ffmpeg ready",
        "env.ffmpeg_missing": "No usable ffmpeg found (4.0 or newer required)",
        "env.ffmpeg_missing_long": "No usable ffmpeg was found: audio can't be extracted and video is limited to single-file formats with a built-in audio track. See the README for how to install it.",

        # Desktop app
        "gui.subtitle": "YouTube, Bilibili, X and 1000+ sites · Only download what you have the right to save",
        "gui.urls": "Links",
        "gui.urls_hint": "One per line; pasting text that contains links is fine",
        "gui.save_to": "Save to",
        "gui.browse": "Browse\u2026",
        "gui.open_after": "Open folder when done",
        "gui.clear": "Clear",
        "gui.open_folder": "Open folder",
        "gui.log": "Log",
        "gui.clear_log": "Clear log",
        "gui.ready": "Ready",
        "gui.preparing": "Preparing\u2026",
        "gui.cancelling": "Cancelling\u2026",
        "gui.all_done": "All done",
        "gui.partial_done": "Finished (some tasks failed)",
        "gui.error_state": "Error",
        "gui.task_line": "{n} task(s), mode: {mode}, saving to {dir}",
        "gui.parsing": "[{i}/{n}] Resolving: {url}",
        "gui.with_stream": " ({stream})",
        "gui.task_done": "[{i}] Done  {url}",
        "gui.task_failed": "[{i}] Failed  {url} (see the error above)",
        "gui.task_cancelled": "[{i}] Cancelled  {url}",
        "gui.warn": "Warning: {msg}",
        "gui.err": "Error: {msg}",
        "gui.summary": "Finished: {ok} succeeded, {fail} failed",
        "gui.summary_cancelled": "Finished: {ok} succeeded, {fail} failed, cancelled",
        "gui.fatal": "An error occurred: {msg}",
        "gui.need_url": "Please enter at least one link",
        "gui.need_dir": "Please choose a folder to save to",
        "gui.cannot_create_dir": "Could not create the save folder:\n{err}",
        "gui.need_ffmpeg": ("Extracting audio needs ffmpeg 4.0 or newer, and no usable copy was found on this computer.\n\n"
                            "Install it either way, then reopen this app:\n\n"
                            "  pip install imageio-ffmpeg\n  winget install ffmpeg"),
        "gui.confirm_exit": "A download is still running. Quit anyway?",

        # Web app
        "web.url_placeholder": "Paste one or more links, one per line\u2026",
        "web.subfolder": "Subfolder",
        "web.subfolder_placeholder": "Default folder if empty",
        "web.browser_label": "Sign-in (on the device running the server)",
        "web.save_to": "Saves to: {dir}",
        "web.tasks": "Tasks",
        "web.no_tasks": "No tasks yet. Paste a link above to start.",
        "web.clear_finished": "Clear finished",
        "web.files": "Downloaded files",
        "web.no_files": "No files yet",
        "web.refresh": "Refresh",
        "web.save_device": "Save to this device",
        "web.remove": "Remove",
        "web.added": "Added {n} task(s)",
        "web.need_url": "Enter at least one link first",
        "web.bad_subfolder": "The subfolder can't contain \"..\" or a drive letter",
        "web.server_error": "Request failed: {msg}",
        "web.offline": "Can't reach the download service. Make sure it is running in the terminal / Termux.",
        "web.android_storage": "Tip: run termux-setup-storage in Termux and allow access so files can be saved straight to your phone's Downloads folder.",
        "web.lan_note": "Phones and computers on the same network can also use it by opening {url} in a browser.",
        "web.token_title": "Access code required",
        "web.token_hint": "The code is shown in the terminal where the server was started.",
        "web.token_placeholder": "Enter access code",
        "web.token_bad": "Incorrect access code",
        "web.connect": "Connect",
    },
}


def normalize_lang(value):
    """把 zh-CN / zh_Hans / en_US 之类的语言标签归一成 zh 或 en；其他语言返回 None"""
    if not value:
        return None
    value = str(value).replace("-", "_").lower()
    if value.startswith("zh"):
        return "zh"
    if value.startswith("en"):
        return "en"
    return None


def detect_system_lang(default="en"):
    """按系统语言设置推断界面语言"""
    candidates = []
    if sys.platform == "win32":
        try:
            import ctypes
            candidates.append(locale.windows_locale.get(ctypes.windll.kernel32.GetUserDefaultUILanguage()))
        except (AttributeError, OSError, ValueError):
            pass
    candidates += [os.environ.get(k) for k in ("LANGUAGE", "LC_ALL", "LC_MESSAGES", "LANG")]
    try:
        candidates.append(locale.getlocale()[0])
    except ValueError:
        pass
    for candidate in candidates:
        lang = normalize_lang(candidate)
        if lang:
            return lang
    return default


def t(lang, key, **kwargs):
    """取某一语言的文案；缺失时回退到中文，再缺失就原样返回 key"""
    text = STRINGS.get(lang, {}).get(key) or STRINGS["zh"].get(key) or key
    return text.format(**kwargs) if kwargs else text
