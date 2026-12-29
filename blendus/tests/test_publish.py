import json
import os
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import publish as pb  # noqa: E402

DAY = date(2026, 12, 30)


class Fake(pb.Blendus):
    def __init__(self, username="blendus_wedding"):
        super().__init__("SECRET", sleep=lambda s: None)
        self.username, self.sent = username, []

    def _send(self, method, url, params):
        path = url.split(pb.ig.VERSION + "/")[1]
        if method == "POST":
            self.sent.append((path, params))
            return {"id": "M"}
        if path == pb.ig.IG_ID:
            return {"username": self.username}
        if path.endswith("/media"):
            return {"data": []}
        if "permalink" in params["fields"]:
            return {"permalink": "https://example.com/p/1"}
        return {"status_code": "FINISHED"}


class PublishTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        folder = self.root / "posts" / "r001"
        folder.mkdir(parents=True)
        box = lambda name: (16).to_bytes(4, "big") + name + b"\0" * 8  # noqa: E731
        (folder / "reel.mp4").write_bytes(box(b"ftyp") + box(b"moov") + box(b"mdat"))
        (folder / "caption.txt").write_text("문구 #입장곡", encoding="utf-8")
        (folder / "post.json").write_text(json.dumps({"title": "곡", "song": "노래", "publish_date": str(DAY)}))
        os.environ.update(GITHUB_REPOSITORY="o/r", GITHUB_SHA="abc", GITHUB_RUN_ID="7")
        os.environ.pop("GITHUB_OUTPUT", None)

    def run_day(self, api, day=DAY):
        return pb.ig.run_publish(pb.load_posts(self.root), api, day, reels=True)

    def test_publishes_once_to_blendus(self):
        api = Fake()
        self.assertTrue(self.run_day(api))
        self.assertEqual([p for p, _ in api.sent],
                         ["17841434605385086/media", "17841434605385086/media_publish"])
        self.assertIn("/blendus/posts/r001/reel.mp4", api.sent[0][1]["video_url"])
        self.assertIsNone(self.run_day(api))
        self.assertEqual(len(api.sent), 2)
        pb.write_index(self.root)
        index = json.loads((self.root / "posts" / "index.json").read_text(encoding="utf-8"))
        self.assertEqual([(r["song"], r["permalink"]) for r in index], [("노래", "https://example.com/p/1")])
        text = pb.message("success", "r001", self.root / "posts")
        self.assertTrue(text.startswith("[블렌더스] 게시 완료"))

    def test_wrong_account_stops(self):
        api = Fake("sahoenam")
        with self.assertRaises(pb.ig.Failure):
            self.run_day(api)
        self.assertEqual(api.sent, [])

    def test_no_post_today(self):
        api = Fake()
        self.assertIsNone(self.run_day(api, date(2026, 12, 31)))
        self.assertEqual(api.sent, [])


if __name__ == "__main__":
    unittest.main()
