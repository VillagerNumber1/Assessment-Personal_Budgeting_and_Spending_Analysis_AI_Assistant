"""彩蛋 BGM：查找顺序、标题/描述、导入与重置。

不碰真实的 data/ 和 audio_effects/：临时目录放在项目 `.test-tmp/`。
"""
import json
import pathlib
import shutil
import unittest

import music

BASE = pathlib.Path(__file__).resolve().parent.parent / ".test-tmp" / "music"


class MusicTest(unittest.TestCase):
    def setUp(self):
        shutil.rmtree(BASE, ignore_errors=True)
        self.data = BASE / "data"
        self.sounds = BASE / "sounds"
        self.data.mkdir(parents=True)
        self.sounds.mkdir(parents=True)
        self.old = (music.DATA_DIR, music.SOUNDS_DIR, music.META)
        music.DATA_DIR = self.data
        music.SOUNDS_DIR = self.sounds
        music.META = self.data / "bgm.json"

    def tearDown(self):
        music.DATA_DIR, music.SOUNDS_DIR, music.META = self.old
        shutil.rmtree(BASE, ignore_errors=True)

    def test_nothing_available(self):
        # 没有本地文件时不再算「没有 BGM」，而是回落到网易云在线默认。
        d = music.current()
        self.assertTrue(d["has"])
        self.assertTrue(d["remote"])
        self.assertFalse(d["custom"])
        self.assertEqual(d["url"], music.DEFAULT_REMOTE_URL)
        self.assertIsNone(music.file_path())

    def test_default_music_name(self):
        (self.sounds / "music.flac").write_bytes(b"flac")
        d = music.current()
        self.assertTrue(d["has"])
        self.assertFalse(d["custom"])
        self.assertFalse(d["remote"])
        self.assertEqual(d["title"], "陈致逸 - 旅人")
        self.assertIn("分享给全体评委", d["description"])
        self.assertIn("眺望", d["lyrics"])

    def test_default_ignores_other_audio_files(self):
        (self.sounds / "start.ogg").write_bytes(b"x")
        (self.sounds / "sleep.flac").write_bytes(b"flac")
        self.assertTrue(music.current()["has"])
        self.assertTrue(music.current()["remote"])
        self.assertIsNone(music.file_path())

    def test_custom_wins_and_uses_meta(self):
        (self.sounds / "music.flac").write_bytes(b"flac")
        (self.data / "bgm.mp3").write_bytes(b"mp3")
        music.META.write_text(json.dumps({"title": "我的歌", "description": "自定义BGM~"},
                                         ensure_ascii=False), encoding="utf-8")
        d = music.current()
        self.assertTrue(d["custom"])
        self.assertFalse(d["remote"])
        self.assertEqual(d["title"], "我的歌")
        self.assertEqual(d["description"], "自定义BGM~")
        self.assertTrue(str(music.file_path()).endswith("bgm.mp3"))

    def test_save_upload_uses_filename_stem(self):
        d = music.save_upload("晚上写代码.mp3", b"mp3-bytes")
        self.assertTrue(d["custom"])
        self.assertEqual(d["title"], "晚上写代码")
        self.assertEqual(d["description"], "自定义BGM~")
        self.assertTrue((self.data / "bgm.mp3").exists())

    def test_save_upload_rejects_unknown_ext(self):
        with self.assertRaises(ValueError):
            music.save_upload("x.exe", b"x")

    def test_reset_removes_custom_and_returns_default(self):
        (self.sounds / "music.flac").write_bytes(b"flac")
        music.save_upload("临时.mp3", b"mp3")
        self.assertTrue(music.current()["custom"])
        d = music.reset()
        self.assertFalse(d["custom"])
        self.assertFalse(d["remote"])
        self.assertEqual(d["title"], "陈致逸 - 旅人")
        self.assertFalse((self.data / "bgm.mp3").exists())
        self.assertFalse(music.META.exists())


if __name__ == "__main__":
    unittest.main()
