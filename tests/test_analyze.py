import tempfile
import unittest
import json
from pathlib import Path
from unittest.mock import patch

import cv2
import numpy as np

from scripts import analyze as a


class AnalysisTests(unittest.TestCase):
    def test_share(self):
        self.assertEqual(a.share_url(r"复制打开 https\://v.douyin.com/Ab_c-/ 好"),
                         "https://v.douyin.com/Ab_c-/")
        self.assertEqual(a.share_url("https://www.douyin.com/video/123?ref=test"),
                         "https://www.douyin.com/video/123")

    def test_bad_input(self):
        for s in ("https://example.com/x", "https://v.douyin.com.example.com/abc/",
                  "https://v.douyin.com/a/ https://v.douyin.com/b/"):
            with self.assertRaises(ValueError):
                a.share_url(s)

    def test_origin(self):
        self.assertTrue(a.trusted("https://v1.douyinvod.com/x", "douyinvod.com"))
        for host in ["notdouyinvod.com", "douyinvod.com:8080", "fake@douyinvod.com"]:
            self.assertFalse(a.trusted("https://" + host, "douyinvod.com"))

    def test_sampling(self):
        self.assertEqual(a.indices(1, 24, 6, 36), [0])
        self.assertEqual(a.indices(30001, 30, 1, 3), [0, 15000, 30000])

    def test_missing_video(self):
        with tempfile.TemporaryDirectory() as root:
            invalid = Path(root) / "bad.mp4"
            invalid.write_bytes(b"")
            with self.assertRaises(ValueError):
                a.probe(invalid)

    def test_local_movie(self):
        with tempfile.TemporaryDirectory() as root:
            out = Path(root)
            path = out / "测试 video.mp4"
            writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), 10, (80, 48))
            self.assertTrue(writer.isOpened())
            for i in range(30):
                writer.write(np.full((48, 80, 3), i * 8, dtype=np.uint8))
            writer.release()
            a.sample(path, out, 0.5, 3)
            data = json.loads((out / "frames.json").read_text(encoding="utf-8"))
            self.assertEqual(data["duration_seconds"], 3)
            self.assertFalse(data["audio_analyzed"])
            frames = data["frames"]
            self.assertEqual([f["seconds"] for f in frames], [0, 1.4, 2.9])
            images = [cv2.imdecode(np.frombuffer((out / f["file"]).read_bytes(), np.uint8),
                                   cv2.IMREAD_COLOR) for f in frames]
            self.assertLess(images[0].mean(), 10)
            self.assertGreater(images[-1].mean(), 210)

    @patch("scripts.analyze.discover", return_value=(30, ["a", "b"], "123"))
    @patch("requests.get")
    def test_skip_wrong_duration(self, get, _):
        r = get.return_value.__enter__.return_value
        r.status_code, r.headers = 200, {"Content-Type": "video/mp4"}
        r.iter_content.return_value = [b"data"]
        with tempfile.TemporaryDirectory() as root, patch.object(
            a, "probe", side_effect=[(30, 90, 3), (30, 900, 30)]
        ):
            self.assertEqual(a.fetch_verified("link", "chrome", Path(root) / "clip"), "123")
            self.assertEqual(get.call_count, 2)
