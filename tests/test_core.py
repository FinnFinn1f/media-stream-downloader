import unittest
from pathlib import Path

from downloader.core import DEFAULTS, build_opts, extract_urls, normalize_options, resolve_subdir

HOOKS = (lambda d: None, lambda d: None, None)


def make_opts(**overrides):
    args = dict(mode="video", quality="1080", fmt="mp3", bitrate="192", browser=None,
                playlist=False, ffmpeg="/bin/ffmpeg", hooks=HOOKS)
    args.update(overrides)
    return build_opts("out", **args)


class ExtractUrlsTest(unittest.TestCase):
    def test_finds_urls_in_pasted_text(self):
        text = "看这个 https://a.com/x?y=1，还有 http://b.com/p 以及 https://a.com/x?y=1（重复）"
        self.assertEqual(extract_urls(text), ["https://a.com/x?y=1", "http://b.com/p"])

    def test_strips_trailing_punctuation(self):
        text = "https://a.com/x. https://b.com/y! (https://c.com/z) https://d.com/w。"
        self.assertEqual(extract_urls(text),
                         ["https://a.com/x", "https://b.com/y", "https://c.com/z", "https://d.com/w"])

    def test_empty_input(self):
        self.assertEqual(extract_urls(""), [])
        self.assertEqual(extract_urls(None), [])
        self.assertEqual(extract_urls("这里没有链接"), [])


class NormalizeOptionsTest(unittest.TestCase):
    def test_unknown_values_fall_back_to_defaults(self):
        junk = {"mode": "exe", "quality": "4k", "fmt": "rmvb", "bitrate": 7, "browser": "opera", "playlist": "yes"}
        self.assertEqual(normalize_options(junk), DEFAULTS)
        self.assertEqual(normalize_options(None), DEFAULTS)

    def test_valid_values_are_kept(self):
        data = {"mode": "audio", "quality": "720", "fmt": "flac", "bitrate": "320", "browser": "edge", "playlist": True}
        self.assertEqual(normalize_options(data), data)


class BuildOptsTest(unittest.TestCase):
    def test_video_format_prefers_h264_and_tolerates_unknown_fields(self):
        self.assertEqual(make_opts()["format"],
                         "bestvideo[vcodec^=avc1][height<=?1080]+(bestaudio[acodec^=mp4a]/bestaudio)"
                         "/bestvideo[height<=?1080]+bestaudio/best[height<=?1080]")
        self.assertEqual(make_opts(quality="best")["format"],
                         "bestvideo[vcodec^=avc1]+(bestaudio[acodec^=mp4a]/bestaudio)/bestvideo+bestaudio/best")

    def test_without_ffmpeg_only_single_file_formats(self):
        opts = make_opts(ffmpeg=None)
        self.assertEqual(opts["format"],
                         "best[vcodec^=avc1][acodec!=?none][height<=?1080]/best[vcodec!=?none][acodec!=?none][height<=?1080]")
        self.assertNotIn("ffmpeg_location", opts)

    def test_audio_options(self):
        self.assertEqual(make_opts(mode="audio")["format"], "bestaudio/best")
        self.assertEqual(make_opts(mode="audio")["postprocessors"],
                         [{"key": "FFmpegExtractAudio", "preferredcodec": "mp3", "preferredquality": "192"}])
        # 无损格式不需要码率
        self.assertEqual(make_opts(mode="audio", fmt="flac")["postprocessors"],
                         [{"key": "FFmpegExtractAudio", "preferredcodec": "flac"}])

    def test_playlist_and_browser(self):
        opts = make_opts(playlist=True, browser="firefox")
        self.assertFalse(opts["noplaylist"])
        self.assertIn("playlist_title", opts["outtmpl"])
        self.assertEqual(opts["cookiesfrombrowser"], ("firefox",))
        opts = make_opts()
        self.assertTrue(opts["noplaylist"])
        self.assertNotIn("playlist_title", opts["outtmpl"])
        self.assertNotIn("cookiesfrombrowser", opts)


class ResolveSubdirTest(unittest.TestCase):
    def test_resolves_inside_base(self):
        base = Path("downloads")
        self.assertEqual(resolve_subdir(base, ""), base)
        self.assertEqual(resolve_subdir(base, None), base)
        self.assertEqual(resolve_subdir(base, "  音乐/2026 "), base / "音乐" / "2026")
        self.assertEqual(resolve_subdir(base, r"a\b"), base / "a" / "b")
        self.assertEqual(resolve_subdir(base, "bad:name?"), base / "bad_name_")

    def test_rejects_escaping_paths(self):
        for sub in ("..", "../x", "a/../b", "a\\..\\b", "/../x"):
            with self.subTest(sub=sub):
                self.assertIsNone(resolve_subdir(Path("downloads"), sub))


if __name__ == "__main__":
    unittest.main()
