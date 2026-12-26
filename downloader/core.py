# -*- coding: utf-8 -*-
"""桌面界面和网页界面共用的下载核心。不依赖 tkinter，可在 Termux 等无图形环境里运行。"""
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import webbrowser
from pathlib import Path

# 画质：id → 最大高度（0 表示不限）。顺序即界面上的显示顺序
QUALITIES = {"best": 0, "1080": 1080, "720": 720, "480": 480}
AUDIO_FORMATS = ("mp3", "m4a", "opus", "flac", "wav")
LOSSY_FORMATS = ("mp3", "m4a", "opus")  # 只有这几种需要指定码率
AUDIO_BITRATES = ("320", "256", "192", "128")
# 能读取登录信息的浏览器；None 表示不使用
BROWSERS = (None, "chrome", "edge", "firefox", "brave")
DEFAULTS = {"mode": "video", "quality": "1080", "fmt": "mp3", "bitrate": "192", "browser": None, "playlist": False}
SETTINGS_FILE = Path.home() / ".media_downloader_settings.json"

# 网址里不会出现中日韩文字和全角符号：中文句子没有空格分词，遇到它们就说明网址已经结束了
URL_RE = re.compile(r"https?://[^\s<>\"'\u2e80-\u9fff\uac00-\ud7af\uff00-\uffef]+")
# 网址后面紧跟的标点不属于网址：既包括英文标点，也包括弯引号等成对符号
TRAILING_PUNCTUATION = ".,;:!?)]}'\"’‘“”"


def normalize_options(data):
    """校验界面传来的选项；非法值一律回退到默认值，旧设置或伪造请求都不会传到 yt-dlp"""
    data = data if isinstance(data, dict) else {}
    opts = dict(DEFAULTS)
    if data.get("mode") in ("video", "audio"):
        opts["mode"] = data["mode"]
    if data.get("quality") in QUALITIES:
        opts["quality"] = data["quality"]
    if data.get("fmt") in AUDIO_FORMATS:
        opts["fmt"] = data["fmt"]
    if data.get("bitrate") in AUDIO_BITRATES:
        opts["bitrate"] = data["bitrate"]
    browser = data.get("browser")
    if browser in BROWSERS:  # 注意 None 也是合法取值（不使用），所以要先取值再判断
        opts["browser"] = browser
    opts["playlist"] = data.get("playlist") is True
    return opts


def build_opts(out_dir, *, mode, quality, fmt, bitrate, browser, playlist, ffmpeg, hooks):
    """根据选项生成 yt-dlp 参数；hooks 为 (progress_hook, pp_hook, logger)。

    过滤条件里的 ? 表示“字段未知时也放行”，否则直接粘贴一个媒体文件直链时会选不到任何格式。
    """
    progress_hook, pp_hook, logger = hooks
    max_h = QUALITIES.get(quality, 0)
    has_ff = bool(ffmpeg)
    limit = f"[height<=?{max_h}]" if max_h else ""

    if mode == "audio":
        format_spec = "bestaudio/best"
    elif has_ff:
        # 优先 H.264 + AAC（播放器兼容性最好），没有时再退回其他编码
        format_spec = (f"bestvideo[vcodec^=avc1]{limit}+(bestaudio[acodec^=mp4a]/bestaudio)"
                       f"/bestvideo{limit}+bestaudio/best{limit}")
    else:  # 没有 ffmpeg 就无法合并音视频，只能选自带音轨的单文件
        format_spec = (f"best[vcodec^=avc1][acodec!=?none]{limit}"
                       f"/best[vcodec!=?none][acodec!=?none]{limit}")

    # 非播放列表的链接即使勾了“下载整个播放列表”，也直接落在保存目录下
    outtmpl = os.path.join(
        out_dir,
        "%(playlist_title&{}|)s",
        "%(playlist_autonumber&{:03d} - |)s%(title).120B.%(ext)s",
    ) if playlist else os.path.join(out_dir, "%(title).120B.%(ext)s")

    opts = {
        "outtmpl": outtmpl,
        "format": format_spec,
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
        pp = {"key": "FFmpegExtractAudio", "preferredcodec": fmt}
        if fmt in LOSSY_FORMATS:
            pp["preferredquality"] = bitrate
        opts["postprocessors"] = [pp]
    if browser:
        opts["cookiesfrombrowser"] = (browser,)
    return opts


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


def extract_urls(text):
    """从输入文本中提取所有网址（允许直接粘贴带链接的文字）"""
    seen, urls = set(), []
    for u in URL_RE.findall(text or ""):
        u = u.rstrip(TRAILING_PUNCTUATION)
        if u not in seen:
            seen.add(u)
            urls.append(u)
    return urls


def resolve_subdir(base, sub):
    """把用户填的子文件夹解析为 base 之内的一级或多级目录；含 .. 时返回 None"""
    segments = []
    for raw in re.split(r"[\\/]+", sub or ""):
        if raw.strip() == "..":  # 必须在清理末尾点号之前判断，否则 ".." 会被当成空段
            return None
        seg = re.sub(r'[<>:"|?*\x00-\x1f]', "_", raw.strip()).rstrip(". ")
        if seg not in ("", "."):
            segments.append(seg)
    return Path(base).joinpath(*segments) if segments else Path(base)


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


def is_android():
    """是否运行在 Termux 之类的安卓 Python 环境里"""
    return "ANDROID_ROOT" in os.environ


def android_storage_ready():
    """Termux 是否已被授予存储权限（授权后 ~/storage/downloads 指向系统的“下载”目录）"""
    return (Path.home() / "storage" / "downloads").is_dir()


def default_download_dir():
    """默认保存目录：电脑上是“下载”文件夹；安卓上优先用系统“下载”目录里的子文件夹"""
    home = Path.home()
    if is_android():
        shared = home / "storage" / "downloads"
        return shared / "MediaDownloader" if shared.is_dir() else home / "downloads"
    for name in ("Downloads", "downloads"):
        if (home / name).is_dir():
            return home / name
    return home / "Downloads"


def lan_ip():
    """本机在局域网里的地址；取不到时返回 None"""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))  # UDP 不会真的发包，只是让系统选出默认网卡
            return s.getsockname()[0]
    except OSError:
        return None


def open_in_browser(url):
    if is_android():
        opener = shutil.which("termux-open-url")
        if opener:
            try:
                subprocess.Popen([opener, url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                 creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                return
            except OSError:
                pass
    webbrowser.open(url)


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
