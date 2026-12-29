"""服务端端到端测试：在本机起一个服务，用同进程的小文件服务器当“网站”，不依赖外网。"""
import functools
import json
import shutil
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from downloader import server
from downloader.core import find_ffmpeg

FIXTURES = Path(__file__).parent / "fixtures"
SLOW_SIZE = 2 * 1024 * 1024


class FixtureHandler(SimpleHTTPRequestHandler):
    """提供测试用的小媒体文件；/slow.mp4 故意下得很慢，用来测试取消"""

    def log_message(self, *args):
        pass

    def do_GET(self):
        if not self.path.startswith("/slow.mp4"):
            return super().do_GET()
        self.send_response(200)
        self.send_header("Content-Type", "video/mp4")
        self.send_header("Content-Length", str(SLOW_SIZE))
        self.end_headers()
        chunk = b"\0" * 8192
        try:
            for _ in range(SLOW_SIZE // len(chunk)):
                self.wfile.write(chunk)
                self.wfile.flush()
                time.sleep(0.01)
        except OSError:
            pass  # 客户端取消下载后断开


def request(method, url, body=None, headers=None):
    """返回 (状态码, 响应头, 响应体)；4xx / 5xx 不抛异常"""
    if body is not None and not isinstance(body, bytes):
        body = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(url, data=body, method=method,
                                 headers={"Content-Type": "application/json", **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            return resp.status, dict(resp.headers), resp.read()
    except urllib.error.HTTPError as err:
        return err.code, dict(err.headers), err.read()


class ServerTestCase(unittest.TestCase):
    TOKEN = None

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="media-downloader-test-"))
        self.downloads = self.tmp / "downloads"
        self.downloads.mkdir()
        self.fixtures = ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(FixtureHandler, directory=str(FIXTURES)))
        threading.Thread(target=self.fixtures.serve_forever, daemon=True).start()
        self.srv = server.DownloadServer(self.downloads, port=0, token=self.TOKEN, ffmpeg=None)
        self.srv.start()
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.base = self.srv.local_url
        self.fixture_base = "http://127.0.0.1:%d" % self.fixtures.server_address[1]

    def tearDown(self):
        self.srv.shutdown()
        self.fixtures.shutdown()
        self.fixtures.server_close()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def api(self, method, path, body=None, headers=None):
        status, _, raw = request(method, self.base + path, body, headers)
        return status, json.loads(raw) if raw else None

    def get_job(self, job_id):
        return next(job for job in self.api("GET", "/api/jobs")[1] if job["id"] == job_id)

    def wait_for(self, job_id, timeout=60):
        deadline = time.time() + timeout
        while time.time() < deadline:
            job = self.get_job(job_id)
            if job["state"] in server.FINISHED_STATES:
                return job
            time.sleep(0.1)
        self.fail("任务没有在规定时间内结束 / job did not finish in time: %r" % job)


class ServerTest(ServerTestCase):
    def test_page_and_assets_are_served(self):
        status, headers, body = request("GET", self.base + "/")
        self.assertEqual(status, 200)
        self.assertTrue(headers["Content-Type"].startswith("text/html"))
        self.assertIn(b"<textarea", body)
        # 访问码区分大小写：iPhone 的键盘不能把首字母自动大写
        self.assertRegex(body.decode("utf-8"), r'id="token-input"[^>]*autocapitalize="off"')
        self.assertIn(b'rel="apple-touch-icon" href="/icons/apple-touch-icon.png"', body)
        for path in ("/style.css", "/app.js", "/manifest.json", "/sw.js", "/icons/icon-192.png", "/icons/icon-512.png",
                     "/icons/apple-touch-icon.png"):
            with self.subTest(path=path):
                self.assertEqual(request("GET", self.base + path)[0], 200)

    def test_static_files_cannot_escape_web_dir(self):
        for path in ("/../downloader/server.py", "/%2e%2e/downloader/server.py", "/..%5cdownloader%5cserver.py", "/nope.js"):
            with self.subTest(path=path):
                self.assertEqual(request("GET", self.base + path)[0], 404)

    def test_i18n_endpoint(self):
        status, data = self.api("GET", "/api/i18n?lang=zh")
        self.assertEqual(status, 200)
        self.assertEqual(data["app.title"], "流媒体下载器")
        self.assertEqual(self.api("GET", "/api/i18n?lang=en")[1]["app.title"], "Media Downloader")
        self.assertEqual(self.api("GET", "/api/i18n?lang=zz")[1]["app.title"], "Media Downloader")  # 未知语言回退

    def test_status(self):
        status, data = self.api("GET", "/api/status")
        self.assertEqual(status, 200)
        self.assertEqual(Path(data["download_dir"]), self.downloads.resolve())
        self.assertEqual(data["ffmpeg"], bool(find_ffmpeg()))
        self.assertEqual(data["languages"], ["zh", "en"])
        self.assertIsNone(data["lan_url"])  # 仅本机模式

    def test_download_direct_link_end_to_end(self):
        # 链接前后带着文字和中文标点，也能被正确提取；直链的分辨率未知，靠宽容过滤才能选到格式
        urls = "分享 %s，再看这个 %s。" % (self.fixture_base + "/page.html", self.fixture_base + "/sample.mp4")
        status, jobs = self.api("POST", "/api/jobs", {"urls": urls, "options": {"mode": "video", "quality": "1080"}})
        self.assertEqual(status, 201)
        self.assertEqual(len(jobs), 2)
        self.assertEqual(jobs[0]["state"], "queued")

        bad, good = jobs
        self.assertEqual(self.wait_for(good["id"])["state"], "done")
        self.assertEqual(self.wait_for(bad["id"])["state"], "error")
        self.assertTrue(bad["error"] or any(level == "error" for level, _ in self.get_job(bad["id"])["messages"]))
        self.assertEqual(sorted(p.name for p in self.downloads.iterdir()), ["sample.mp4"])
        self.assertEqual(self.get_job(good["id"])["files"], ["sample.mp4"])

        status, listing = self.api("GET", "/api/files")
        self.assertEqual([item["name"] for item in listing], ["sample.mp4"])
        self.assertEqual(listing[0]["size"], (FIXTURES / "sample.mp4").stat().st_size)

    @unittest.skipUnless(find_ffmpeg(), "需要 ffmpeg / needs ffmpeg")
    def test_audio_extraction_end_to_end(self):
        status, jobs = self.api("POST", "/api/jobs", {"urls": self.fixture_base + "/tone.m4a",
                                                      "options": {"mode": "audio", "fmt": "mp3", "bitrate": "128"},
                                                      "subfolder": "music"})
        self.assertEqual(status, 201)
        job = self.wait_for(jobs[0]["id"])
        self.assertEqual(job["state"], "done", job)
        self.assertEqual(job["files"], ["music/tone.mp3"])
        self.assertTrue((self.downloads / "music" / "tone.mp3").stat().st_size > 0)

    def test_cancel_running_job(self):
        _, jobs = self.api("POST", "/api/jobs", {"urls": self.fixture_base + "/slow.mp4"})
        job_id = jobs[0]["id"]
        deadline = time.time() + 20
        while time.time() < deadline:
            job = self.get_job(job_id)
            if job["state"] == "running" and job["done_bytes"] > 0:
                break
            time.sleep(0.05)
        self.assertEqual(job["state"], "running")
        self.assertGreater(job["done_bytes"], 0)
        self.assertEqual(self.api("POST", "/api/jobs/%d/cancel" % job_id)[0], 200)
        self.assertEqual(self.wait_for(job_id)["state"], "cancelled")

    def test_cancel_and_remove_rules(self):
        _, jobs = self.api("POST", "/api/jobs", {"urls": self.fixture_base + "/sample.mp4"})
        job_id = jobs[0]["id"]
        self.wait_for(job_id)
        self.assertEqual(self.api("DELETE", "/api/jobs/999999")[0], 404)
        self.assertEqual(self.api("DELETE", "/api/jobs/%d" % job_id)[0], 200)
        self.assertEqual(self.api("GET", "/api/jobs")[1], [])
        # 排队中的任务可以不等工作线程直接取消
        queued = self.srv.add_job("http://example.invalid/x.mp4", self.downloads, {})
        self.srv.cancel_job(queued)
        self.assertEqual(queued.state, "cancelled")
        self.assertTrue(queued.cancel.is_set())

    def test_bad_requests(self):
        self.assertEqual(self.api("POST", "/api/jobs", {"urls": "这里没有链接"}), (400, {"error": "no_urls"}))
        self.assertEqual(self.api("POST", "/api/jobs", {"urls": "http://x/", "subfolder": "../escape"}),
                         (400, {"error": "bad_subfolder"}))
        self.assertEqual(self.api("POST", "/api/jobs", "not an object")[0], 400)
        self.assertEqual(self.api("POST", "/api/jobs", b"{not json")[0], 400)
        self.assertEqual(self.api("GET", "/api/nothing")[0], 404)

    def test_files_served_with_range_support(self):
        data = bytes(range(256)) * 64  # 16 KB
        (self.downloads / "sub").mkdir()
        (self.downloads / "sub" / "clip.mp4").write_bytes(data)
        url = self.base + "/files/sub/clip.mp4"

        status, headers, body = request("GET", url)
        self.assertEqual((status, body), (200, data))
        self.assertEqual(headers["Content-Type"], "video/mp4")
        self.assertEqual(headers["Accept-Ranges"], "bytes")
        self.assertNotIn("Content-Disposition", headers)

        status, headers, body = request("GET", url, headers={"Range": "bytes=100-199"})
        self.assertEqual((status, body), (206, data[100:200]))
        self.assertEqual(headers["Content-Range"], "bytes 100-199/16384")

        self.assertEqual(request("GET", url, headers={"Range": "bytes=-10"})[2], data[-10:])
        self.assertEqual(request("GET", url, headers={"Range": "bytes=99999-"})[0], 416)
        status, headers, body = request("HEAD", url)
        self.assertEqual((status, body), (200, b""))
        self.assertEqual(headers["Content-Length"], "16384")

        # 网页类文件只能作为附件下载，不能在同源下当页面渲染
        (self.downloads / "page.html").write_text("<script>alert(1)</script>")
        status, headers, _ = request("GET", self.base + "/files/page.html")
        self.assertEqual(status, 200)
        self.assertTrue(headers["Content-Disposition"].startswith("attachment"))

        _, listing = self.api("GET", "/api/files")
        self.assertEqual({item["name"] for item in listing}, {"sub/clip.mp4", "page.html"})

    def test_files_cannot_escape_download_dir(self):
        (self.tmp / "outside.txt").write_text("secret")
        (self.downloads / "skipped.part").write_bytes(b"x")  # 临时文件不出现在列表里
        for path in ("/files/../outside.txt", "/files/..%2Foutside.txt", "/files/sub", "/files/missing.mp4"):
            with self.subTest(path=path):
                self.assertEqual(request("GET", self.base + path)[0], 404)
        self.assertEqual(self.api("GET", "/api/files")[1], [])


class TokenTest(ServerTestCase):
    TOKEN = "topsecret"

    def test_api_and_files_need_token(self):
        self.assertEqual(self.api("GET", "/api/status")[0], 401)
        self.assertEqual(request("GET", self.base + "/files/x.mp3", headers={"X-Auth-Token": "wrong"})[0], 401)
        # HTTP 头只能装 Latin-1 字符；带重音字母的“错密码”也要被拒绝而不是让服务端出错
        self.assertEqual(request("GET", self.base + "/files/x.mp3", headers={"X-Auth-Token": "pässword"})[0], 401)

        status, data = self.api("GET", "/api/status", headers={"X-Auth-Token": self.TOKEN})
        self.assertEqual(status, 200)
        self.assertEqual(Path(data["download_dir"]), self.downloads.resolve())
        self.assertEqual(self.api("GET", "/api/status?token=" + self.TOKEN)[0], 200)

        # 网页本身和文案表是公开的，否则新设备连“输入访问码”的界面都画不出来
        self.assertEqual(request("GET", self.base + "/")[0], 200)
        self.assertEqual(self.api("GET", "/api/i18n?lang=en")[0], 200)

        (self.downloads / "a.mp3").write_bytes(b"x" * 1000)
        self.assertEqual(request("GET", self.base + "/files/a.mp3", headers={"X-Auth-Token": self.TOKEN})[0], 200)
        self.assertEqual(request("GET", self.base + "/files/a.mp3?token=" + self.TOKEN)[0], 200)


if __name__ == "__main__":
    unittest.main()
