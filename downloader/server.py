# -*- coding: utf-8 -*-
"""网页版服务端。只依赖标准库和 yt-dlp，可在电脑或安卓 Termux 上运行。

    python downloader/server.py              # 仅本机访问
    python downloader/server.py --lan        # 允许局域网内的手机、电脑访问（自动生成访问码）
    python downloader/server.py --open       # 启动后自动打开浏览器
"""
import argparse
import itertools
import json
import mimetypes
import queue
import re
import secrets
import sys
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

try:
    import yt_dlp
    from yt_dlp.utils import DownloadCancelled
except ImportError:
    sys.exit("缺少 yt-dlp，请先运行:  pip install yt-dlp\n"
             "yt-dlp is required:  pip install yt-dlp")

# 允许用 “python downloader/server.py” 直接运行，而不必写成 “python -m downloader.server”
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from downloader import __version__
from downloader.core import (android_storage_ready, build_opts, default_download_dir, extract_urls, find_ffmpeg,
                             is_android, lan_ip, normalize_options, open_in_browser, resolve_subdir)
from downloader.i18n import LANGS, STRINGS

DEFAULT_PORT = 8420
WEB_DIR = Path(__file__).resolve().parent.parent / "web"
MAX_BODY = 1 << 20
PP_NOTES = {"Merger": "pp.merger", "ExtractAudio": "pp.extract", "MoveFiles": "pp.move"}
FINISHED_STATES = ("done", "error", "cancelled")
FILE_TYPES = {
    ".mp4": "video/mp4", ".m4v": "video/mp4", ".webm": "video/webm", ".mkv": "video/x-matroska",
    ".mov": "video/quicktime", ".mp3": "audio/mpeg", ".m4a": "audio/mp4", ".aac": "audio/aac",
    ".opus": "audio/opus", ".ogg": "audio/ogg", ".flac": "audio/flac", ".wav": "audio/wav",
    ".srt": "text/plain; charset=utf-8", ".vtt": "text/vtt; charset=utf-8",
}
# 这些类型在浏览器里会执行脚本，只能作为附件下载，不能当网页渲染
ACTIVE_TYPES = {".html", ".htm", ".xhtml", ".svg", ".xml", ".js", ".mjs"}


class Job:
    """一个下载任务：一条网址加一组选项。

    进度字段由工作线程写入、由接口线程读取，都是整体赋值，所以不需要加锁。
    """

    _ids = itertools.count(1)

    def __init__(self, url, out_dir, root, options):
        self.id = next(self._ids)
        self.url = url
        self.out_dir = out_dir
        self.root = root
        self.options = options
        self.state = "queued"
        self.title = ""
        self.percent = None
        self.done_bytes = 0
        self.total_bytes = None
        self.speed = None
        self.eta = None
        self.playlist_index = None
        self.n_entries = None
        self.note = None  # 后处理阶段的文案 key
        self.files = []  # 相对保存根目录的路径
        self.error = None
        self.messages = []  # [(级别, 文本)] yt-dlp 最近的一些警告和错误
        self.created = time.time()
        self.finished = None
        self.cancel = threading.Event()

    # ---- yt-dlp 的三个回调 ----
    def progress_hook(self, d):
        if self.cancel.is_set():
            raise DownloadCancelled()
        info = d.get("info_dict") or {}
        if not self.title and info.get("title"):
            self.title = info["title"]
        status = d.get("status")
        if status == "downloading":
            total = d.get("total_bytes") or d.get("total_bytes_estimate")
            frag_total = d.get("fragment_count") or d.get("fragment_total") or 0
            if total:
                self.percent = min(100.0, (d.get("downloaded_bytes") or 0) * 100.0 / total)
            elif frag_total:
                self.percent = min(100.0, (d.get("fragment_index") or 0) * 100.0 / frag_total)
            else:
                self.percent = None
            self.done_bytes, self.total_bytes = d.get("downloaded_bytes") or 0, total
            self.speed, self.eta = d.get("speed"), d.get("eta")
            self.playlist_index, self.n_entries = info.get("playlist_index"), info.get("n_entries")
        elif status == "finished":
            self._remember(d.get("filename"))

    def pp_hook(self, d):
        if self.cancel.is_set():
            raise DownloadCancelled()
        status = d.get("status")
        if status == "started":
            self.note = PP_NOTES.get(d.get("postprocessor"), "pp.other")
        elif status == "finished":
            self.note = None
            self._remember((d.get("info_dict") or {}).get("filepath"))

    def add_message(self, level, msg):
        self.messages.append((level, str(msg)))
        del self.messages[:-20]
        if level == "error":
            self.error = str(msg)

    def _remember(self, path):
        if not path:
            return
        try:
            rel = Path(path).resolve().relative_to(self.root).as_posix()
        except ValueError:  # 文件落在保存目录之外时只记文件名
            rel = Path(path).name
        if rel not in self.files:
            self.files.append(rel)

    def to_json(self):
        keys = ("id", "url", "state", "title", "percent", "done_bytes", "total_bytes", "speed", "eta",
                "playlist_index", "n_entries", "note", "files", "error", "messages", "created", "finished")
        info = {k: getattr(self, k) for k in keys}
        info["cancelling"] = self.state == "running" and self.cancel.is_set()
        return info


class JobLogger:
    """yt-dlp 约定日志器提供 debug / warning / error 三个方法；这里只保留警告和错误"""

    def __init__(self, job):
        self._job = job

    def debug(self, msg):
        pass

    def warning(self, msg):
        self._job.add_message("warning", msg)

    def error(self, msg):
        self._job.add_message("error", msg)


class DownloadServer:
    def __init__(self, download_dir, *, host="127.0.0.1", port=DEFAULT_PORT, token=None, workers=2, ffmpeg=None):
        self.download_dir = Path(download_dir).resolve()
        self.host = host
        self.port = port
        self.token = token
        self.ffmpeg = find_ffmpeg() if ffmpeg is None else (ffmpeg or None)
        self.workers = max(1, workers)
        self.jobs = {}
        self._lock = threading.Lock()
        self._queue = queue.Queue()
        self._serving = False
        self.httpd = None
        self.local_url = None

    # ---- 生命周期 ----
    def start(self):
        """绑定端口并启动工作线程，返回实际监听的端口；端口被占用时会自动往后尝试"""
        handler = type("Handler", (RequestHandler,), {"server_app": self})
        last_error = None
        for _ in range(20):
            try:
                self.httpd = ThreadingHTTPServer((self.host, self.port), handler)
                break
            except OSError as e:
                last_error = e
                if self.port == 0:
                    break
                self.port += 1
        if self.httpd is None:
            raise last_error or OSError("could not bind")
        self.httpd.daemon_threads = True
        self.port = self.httpd.server_address[1]
        host = "127.0.0.1" if self.host in ("0.0.0.0", "") else self.host
        self.local_url = f"http://{host}:{self.port}"
        for _ in range(self.workers):
            threading.Thread(target=self._work, daemon=True).start()

    def serve_forever(self):
        self._serving = True
        try:
            self.httpd.serve_forever()
        finally:
            self._serving = False

    def shutdown(self):
        if self._serving:
            self.httpd.shutdown()  # 服务循环没在跑时调用它会一直等下去
        self.httpd.server_close()

    # ---- 任务 ----
    def add_job(self, url, out_dir, options):
        job = Job(url, out_dir, self.download_dir, options)
        with self._lock:
            self.jobs[job.id] = job
        self._queue.put(job.id)
        return job

    def list_jobs(self):
        with self._lock:
            return list(self.jobs.values())

    def get_job(self, job_id):
        return self.jobs.get(job_id)

    def clear_finished(self):
        with self._lock:
            for job_id in [j.id for j in self.jobs.values() if j.state in FINISHED_STATES]:
                del self.jobs[job_id]

    def cancel_job(self, job):
        job.cancel.set()
        if job.state == "queued":  # 还没轮到的任务直接结束，不必等工作线程
            job.state = "cancelled"
            job.finished = time.time()

    def remove_job(self, job):
        """只能移除已结束的任务；返回是否移除"""
        if job.state not in FINISHED_STATES:
            return False
        with self._lock:
            self.jobs.pop(job.id, None)
        return True

    def _work(self):
        while True:
            job = self.jobs.get(self._queue.get())
            if job is not None and job.state == "queued":
                self._run(job)

    def _run(self, job):
        job.state = "running"
        opts = build_opts(job.out_dir, ffmpeg=self.ffmpeg, hooks=(job.progress_hook, job.pp_hook, JobLogger(job)),
                          **job.options)
        try:
            job.out_dir.mkdir(parents=True, exist_ok=True)
            with yt_dlp.YoutubeDL(opts) as ydl:
                ret = ydl.download([job.url])
        except Exception as e:  # 读取浏览器登录信息失败等少数错误不会被 ignoreerrors 吞掉
            ret = 1
            job.error = f"{type(e).__name__}: {e}"
        if job.cancel.is_set() or ret == 100:
            job.state = "cancelled"
        elif ret == 0:
            job.state = "done"
        else:
            job.state = "error"
            job.error = job.error or f"yt-dlp exited with code {ret}"
        job.note = job.speed = job.eta = None
        job.files = [f for f in dict.fromkeys(job.files) if (self.download_dir / f).is_file()]
        job.finished = time.time()

    # ---- 给界面用的信息 ----
    def status(self):
        lan_url = None
        if self.host == "0.0.0.0":
            ip = lan_ip()
            if ip:
                lan_url = f"http://{ip}:{self.port}" + (f"?token={self.token}" if self.token else "")
        return {
            "version": __version__,
            "platform": "android" if is_android() else {"win32": "windows", "darwin": "macos"}.get(sys.platform, sys.platform),
            "ffmpeg": bool(self.ffmpeg),
            "download_dir": str(self.download_dir),
            "android_storage_ready": android_storage_ready() if is_android() else True,
            "languages": list(LANGS),
            "lan_url": lan_url,
        }

    def list_files(self):
        items = []
        for p in self.download_dir.rglob("*"):
            if not p.is_file() or p.name.startswith(".") or p.suffix.lower() in (".part", ".ytdl", ".temp"):
                continue
            st = p.stat()
            items.append({"name": p.relative_to(self.download_dir).as_posix(), "size": st.st_size, "mtime": st.st_mtime})
        items.sort(key=lambda item: -item["mtime"])
        return items[:500]

    def file_path(self, name):
        """把 /files/ 后面的名字解析成保存目录之内的文件；越界或不存在时返回 None"""
        try:
            target = (self.download_dir / name).resolve()
            target.relative_to(self.download_dir)
        except (OSError, ValueError):
            return None
        return target if target.is_file() else None


def _disposition(name):
    fallback = name.encode("ascii", "replace").decode().replace('"', "_")
    return f"attachment; filename=\"{fallback}\"; filename*=UTF-8''{urllib.parse.quote(name)}"


class RequestHandler(BaseHTTPRequestHandler):
    server_version = "MediaDownloader/" + __version__
    server_app = None  # 由 DownloadServer.start 注入
    protocol_version = "HTTP/1.1"  # 保持连接，手机上轮询任务状态时不必反复握手
    timeout = 120  # 空闲的保持连接超过两分钟就关掉，免得一直占着线程

    def log_message(self, fmt, *args):
        pass  # 默认会为每个请求打一行日志，服务常驻时太吵

    def do_GET(self):
        self._route("GET")

    def do_HEAD(self):
        self._route("HEAD")

    def do_POST(self):
        self._route("POST")

    def do_DELETE(self):
        self._route("DELETE")

    # ---- 路由 ----
    def _route(self, method):
        try:
            self._dispatch(method)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass  # 客户端中途断开，比如手机浏览器停止一次预览
        except Exception as e:
            try:
                self._json({"error": "internal", "message": f"{type(e).__name__}: {e}"}, 500)
            except OSError:
                pass

    def _dispatch(self, method):
        parsed = urllib.parse.urlsplit(self.path)
        path = urllib.parse.unquote(parsed.path)
        query = urllib.parse.parse_qs(parsed.query)
        app = self.server_app

        # 文案表是公开的：否则还没有访问码的设备连“请输入访问码”这个界面都画不出来
        if method == "GET" and path == "/api/i18n":
            return self._json(STRINGS.get((query.get("lang") or [""])[0]) or STRINGS["en"])

        # 网页本身的静态文件是公开的；其余接口和下载的文件需要访问码
        if method in ("GET", "HEAD") and not path.startswith(("/api/", "/files/")):
            return self._static(path)
        if not self._authorized(query):
            return self._json({"error": "unauthorized"}, 401)

        if method == "GET" and path == "/api/status":
            return self._json(app.status())
        if path == "/api/jobs":
            if method == "GET":
                return self._json([j.to_json() for j in app.list_jobs()])
            if method == "POST":
                return self._create_job()
            if method == "DELETE":
                app.clear_finished()
                return self._json({"ok": True})
        match = re.fullmatch(r"/api/jobs/(\d+)", path)
        if match and method == "DELETE":
            job = app.get_job(int(match.group(1)))
            if job is None:
                return self._json({"error": "not_found"}, 404)
            if not app.remove_job(job):
                return self._json({"error": "still_running"}, 409)
            return self._json({"ok": True})
        match = re.fullmatch(r"/api/jobs/(\d+)/cancel", path)
        if match and method == "POST":
            job = app.get_job(int(match.group(1)))
            if job is None:
                return self._json({"error": "not_found"}, 404)
            app.cancel_job(job)
            return self._json(job.to_json())
        if method == "GET" and path == "/api/files":
            return self._json(app.list_files())
        if method in ("GET", "HEAD") and path.startswith("/files/"):
            return self._send_file(path[len("/files/"):], query)
        self._json({"error": "not_found"}, 404)

    def _authorized(self, query):
        token = self.server_app.token
        if not token:
            return True
        expected = token.encode("utf-8")
        supplied = (self.headers.get("X-Auth-Token") or "", (query.get("token") or [""])[0])
        return any(secrets.compare_digest(value.encode("utf-8"), expected) for value in supplied)

    # ---- 各类响应 ----
    def _send(self, status, body, headers):
        self.send_response(status)
        for key, value in headers.items():
            self.send_header(key, value)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if self.command != "HEAD" and body:
            self.wfile.write(body)

    def _json(self, obj, status=200):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self._send(status, body, {"Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-store"})

    def _read_json(self):
        length = int(self.headers.get("Content-Length") or 0)
        if length > MAX_BODY:
            raise ValueError("request body too large")
        data = self.rfile.read(length) if length > 0 else b"{}"
        parsed = json.loads(data)
        if not isinstance(parsed, dict):
            raise ValueError("expected a JSON object")
        return parsed

    def _create_job(self):
        app = self.server_app
        try:
            data = self._read_json()
        except ValueError:
            return self._json({"error": "bad_json"}, 400)
        text = data.get("urls") or ""
        if isinstance(text, list):
            text = "\n".join(map(str, text))
        urls = extract_urls(text)
        if not urls:
            return self._json({"error": "no_urls"}, 400)
        out_dir = resolve_subdir(app.download_dir, str(data.get("subfolder") or ""))
        if out_dir is None:
            return self._json({"error": "bad_subfolder"}, 400)
        options = normalize_options(data.get("options"))
        jobs = [app.add_job(url, out_dir, options) for url in urls]
        return self._json([j.to_json() for j in jobs], 201)

    def _static(self, path):
        target = (WEB_DIR / ("index.html" if path == "/" else path.lstrip("/"))).resolve()
        if WEB_DIR.resolve() not in target.parents or not target.is_file():
            return self._send(404, b"Not found", {"Content-Type": "text/plain; charset=utf-8"})
        types = {".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8",
                 ".html": "text/html; charset=utf-8", ".json": "application/json",
                 ".webmanifest": "application/manifest+json", ".svg": "image/svg+xml", ".png": "image/png"}
        ctype = types.get(target.suffix.lower()) or mimetypes.guess_type(str(target))[0] or "application/octet-stream"
        # 本地服务，界面更新后要让浏览器立刻拿到新文件
        self._send(200, target.read_bytes(), {"Content-Type": ctype, "Cache-Control": "no-cache"})

    def _send_file(self, name, query):
        app = self.server_app
        fp = app.file_path(name)
        if fp is None:
            return self._json({"error": "not_found"}, 404)
        size = fp.stat().st_size
        start, end, status = 0, size - 1, 200
        match = re.fullmatch(r"bytes=(\d*)-(\d*)", (self.headers.get("Range") or "").strip())
        if match and (match.group(1) or match.group(2)):
            if match.group(1):
                start = int(match.group(1))
                end = int(match.group(2)) if match.group(2) else size - 1
            else:
                start = max(0, size - int(match.group(2)))  # 只要末尾 N 个字节
            end = min(end, size - 1)
            if start >= size or start > end:
                return self._send(416, b"", {"Content-Range": f"bytes */{size}"})
            status = 206
        suffix = fp.suffix.lower()
        headers = {
            "Content-Type": FILE_TYPES.get(suffix) or mimetypes.guess_type(str(fp))[0] or "application/octet-stream",
            "Accept-Ranges": "bytes",
            "Content-Length": str(end - start + 1),
            "Last-Modified": self.date_time_string(fp.stat().st_mtime),
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "sandbox",  # 下载目录里可能有网页文件，不让它在同源下执行脚本
        }
        if status == 206:
            headers["Content-Range"] = f"bytes {start}-{end}/{size}"
        if (query.get("download") or [""])[0] == "1" or suffix in ACTIVE_TYPES:
            headers["Content-Disposition"] = _disposition(fp.name)
        self.send_response(status)
        for key, value in headers.items():
            self.send_header(key, value)
        self.end_headers()
        if self.command == "HEAD":
            return
        with open(fp, "rb") as f:
            f.seek(start)
            remaining = end - start + 1
            while remaining > 0:
                chunk = f.read(min(65536, remaining))
                if not chunk:
                    break
                self.wfile.write(chunk)
                remaining -= len(chunk)


def main(argv=None):
    parser = argparse.ArgumentParser(description="流媒体下载器 · 网页版 / Media Downloader (web)")
    parser.add_argument("--host", help="绑定的地址，默认 127.0.0.1（仅本机）/ address to bind, default 127.0.0.1 (local only)")
    parser.add_argument("--lan", action="store_true",
                        help="允许局域网内的手机、电脑访问 / let phones and computers on the LAN connect")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT, help="端口 / port")
    parser.add_argument("--dir", help="保存目录 / download folder")
    parser.add_argument("--token", help="访问码；--lan 时不指定则自动生成 / access code; auto-generated with --lan")
    parser.add_argument("--jobs", type=int, default=2, help="同时进行的下载数 / concurrent downloads")
    parser.add_argument("--open", action="store_true", help="启动后自动打开浏览器 / open the browser on start")
    args = parser.parse_args(argv)

    host = args.host or ("0.0.0.0" if args.lan else "127.0.0.1")
    token = args.token
    if token is None and host not in ("127.0.0.1", "localhost"):
        token = secrets.token_urlsafe(6)  # 暴露到局域网时必须带访问码
    download_dir = Path(args.dir) if args.dir else default_download_dir()
    download_dir.mkdir(parents=True, exist_ok=True)

    srv = DownloadServer(download_dir, host=host, port=args.port, token=token or None, workers=args.jobs)
    srv.start()
    local_url = srv.local_url + (f"?token={srv.token}" if srv.token else "")
    print(f"流媒体下载器 v{__version__} / Media Downloader v{__version__}")
    print(f"  本机访问 / Open:      {local_url}")
    if srv.host == "0.0.0.0":
        ip = lan_ip()
        lan_url = f"http://{ip}:{srv.port}" if ip else f"http://<局域网地址 / LAN IP>:{srv.port}"
        print(f"  局域网访问 / LAN:     {lan_url}" + (f"?token={srv.token}" if srv.token else "  (无访问码 / no access code)"))
    if srv.token:
        print(f"  访问码 / Access code: {srv.token}")
    print(f"  保存目录 / Saves to:  {srv.download_dir}")
    if not srv.ffmpeg:
        print("  " + STRINGS["zh"]["env.ffmpeg_missing_long"])
        print("  " + STRINGS["en"]["env.ffmpeg_missing_long"])
    print("按 Ctrl+C 停止 / Press Ctrl+C to stop.")
    if args.open:
        threading.Timer(0.6, open_in_browser, [local_url]).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.shutdown()


if __name__ == "__main__":
    main()
