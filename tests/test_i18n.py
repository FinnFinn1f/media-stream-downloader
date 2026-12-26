import re
import unittest

from downloader.core import AUDIO_BITRATES, AUDIO_FORMATS, BROWSERS, QUALITIES
from downloader.i18n import STRINGS, normalize_lang, t


class I18nTest(unittest.TestCase):
    def test_both_languages_have_the_same_keys(self):
        self.assertEqual(set(STRINGS["zh"]), set(STRINGS["en"]))

    def test_placeholders_match(self):
        pattern = re.compile(r"\{(\w+)\}")
        for key, zh in STRINGS["zh"].items():
            with self.subTest(key=key):
                self.assertEqual(sorted(pattern.findall(zh)), sorted(pattern.findall(STRINGS["en"][key])))

    def test_every_placeholder_can_be_filled(self):
        pattern = re.compile(r"\{(\w+)\}")
        for lang, table in STRINGS.items():
            for key, text in table.items():
                with self.subTest(lang=lang, key=key):
                    self.assertTrue(text.strip())
                    filled = text.format(**{name: 1 for name in pattern.findall(text)})
                    self.assertNotIn("{", filled)

    def test_every_option_id_has_a_label(self):
        en = STRINGS["en"]
        for qid in QUALITIES:
            self.assertIn("opt.quality." + qid, en)
        for fmt in AUDIO_FORMATS:
            self.assertIn("opt.fmt." + fmt, en)
        for browser in BROWSERS:
            self.assertIn("opt.browser." + (browser or "none"), en)
        for state in ("queued", "running", "processing", "cancelling", "done", "error", "cancelled"):
            self.assertIn("state." + state, en)

    def test_t_fills_placeholders_and_falls_back(self):
        self.assertEqual(t("en", "web.added", n=3), "Added 3 task(s)")
        self.assertEqual(t("zh", "web.added", n=3), "已添加 3 个任务")
        self.assertEqual(t("en", "no.such.key"), "no.such.key")
        self.assertEqual(t("xx", "app.title"), STRINGS["zh"]["app.title"])  # 未知语言回退到中文
        self.assertEqual(t("en", "state.cancelling"), "Cancelling\u2026")

    def test_normalize_lang(self):
        for value in ("zh", "zh-CN", "zh_Hans_CN", "ZH-cn", "zh_TW.UTF-8"):
            self.assertEqual(normalize_lang(value), "zh", value)
        for value in ("en", "en_US", "en-GB"):
            self.assertEqual(normalize_lang(value), "en", value)
        for value in ("", None, "fr", "ja_JP"):
            self.assertIsNone(normalize_lang(value), value)


if __name__ == "__main__":
    unittest.main()
