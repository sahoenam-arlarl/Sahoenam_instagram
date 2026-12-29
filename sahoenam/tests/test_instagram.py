import json
import os
import shutil
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import instagram as ig  # noqa: E402

SATURDAY = date(2026, 12, 26)


class FakeInstagram(ig.Instagram):
    def __init__(self, username="sahoenam", media=(), publish_error=False, appears=False, host="facebook"):
        super().__init__("SECRET", sleep=lambda s: None)
        self.username, self.media, self.host = username, list(media), host
        self.publish_error, self.appears = publish_error, appears
        self.published, self.posts = 0, []

    def _send(self, method, url, params):
        path = url.split(ig.VERSION + "/")[1]
        if self.host not in url:
            raise ig.ApiError("HTTP 400")
        if method == "GET":
            if path in (ig.IG_ID, "me"):
                return {"username": self.username}
            if path.endswith("/media"):
                return {"data": self.media}
            if path == "debug_token":
                return {"data": {"expires_at": 0}}
            if "permalink" in params["fields"]:
                return {"permalink": "https://example.com/p/1"}
            return {"status_code": "FINISHED"}
        self.posts.append((path, params))
        if path.endswith("media_publish"):
            self.published += 1
            if self.appears:
                self.media.append({"id": "M", "caption": self.posts[-2][1]["caption"]})
            if self.publish_error:
                raise ig.ApiError("timeout", transient=True)
            return {"id": "M"}
        return {"id": f"C{len(self.posts)}"}


class PublishTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root)
        folder = self.root / "posts" / "001"
        folder.mkdir(parents=True)
        for card in (ig.ROOT / "posts" / "001").glob("card_*.jpg"):
            shutil.copy(card, folder)
        (folder / "caption.txt").write_text("문구\n\n#사회남", encoding="utf-8")
        (folder / "post.json").write_text(json.dumps({"publish_date": "2026-12-26"}))
        self.folder = folder
        os.environ.update(GITHUB_REPOSITORY="o/r", GITHUB_SHA="abc")

    def run_publish(self, api, today=SATURDAY, episode="", reels=False):
        return ig.run_publish(ig.load_posts(self.root), api, today, episode, reels)

    def test_publishes_once_with_cards_in_order(self):
        api = FakeInstagram()
        self.run_publish(api)
        self.run_publish(api)
        self.assertEqual(api.published, 1)
        self.assertEqual([p["image_url"][-10:] for _, p in api.posts[:5]],
                         [f"card_{n}.jpg" for n in range(1, 6)])
        self.assertEqual(api.posts[5][1]["children"], "C1,C2,C3,C4,C5")

    def test_wrong_account_never_posts(self):
        for host in ("facebook", "instagram"):
            api = FakeInstagram(username="arlarl_kor", host=host)
            with self.assertRaises(ig.Failure):
                self.run_publish(api)
            self.assertEqual(api.posts, [])

    def test_existing_post_is_only_recorded(self):
        api = FakeInstagram(media=[{"id": "OLD", "caption": "문구\n#사회남"}])
        self.assertEqual(self.run_publish(api)["media_id"], "OLD")
        self.assertEqual(api.posts, [])

    def test_lost_response_does_not_publish_twice(self):
        api = FakeInstagram(publish_error=True, appears=True)
        self.assertEqual(self.run_publish(api)["media_id"], "M")
        self.assertEqual(api.published, 1)

    def test_failed_publish_leaves_no_record(self):
        api = FakeInstagram(publish_error=True)
        with self.assertRaises(ig.Failure):
            self.run_publish(api)
        self.assertEqual(api.published, 1)
        self.assertFalse((self.folder / "published.json").exists())

    def test_only_on_publish_date(self):
        api = FakeInstagram()
        for today, episode in ((date(2026, 12, 25), "001"), (date(2027, 1, 2), "")):
            with self.assertRaises(ig.Failure):
                self.run_publish(api, today, episode)
        self.assertEqual(api.published, 0)
        self.run_publish(api, date(2026, 12, 28), "001")
        self.assertEqual(api.published, 1)

    def test_weekday_folder(self):
        self.folder.rename(self.root / "posts" / "w001")
        api = FakeInstagram()
        self.run_publish(api)
        self.assertEqual(api.published, 1)
        self.assertIn("/posts/w001/card_1.jpg", api.posts[0][1]["image_url"])

    def make_reel(self, boxes=(b"ftyp", b"moov", b"mdat")):
        reel = self.root / "posts" / "r001"
        self.folder.rename(reel)
        for card in reel.glob("card_*.jpg"):
            card.unlink()
        (reel / "reel.mp4").write_bytes(b"".join(b"\0\0\0\x0c" + name + b"data" for name in boxes))
        return reel

    def test_reel(self):
        self.make_reel()
        api = FakeInstagram()
        self.run_publish(api, reels=True)
        self.assertEqual(api.published, 1)
        self.assertEqual(api.posts[0][1]["media_type"], "REELS")
        self.assertTrue(api.posts[0][1]["video_url"].endswith("/sahoenam/posts/r001/reel.mp4"))
        self.run_publish(api, reels=True)
        self.assertEqual(api.published, 1)

    def test_card_and_reel_on_same_day(self):
        spare = self.root / "spare"
        shutil.copytree(self.folder, spare)
        self.make_reel()
        card = spare.rename(self.root / "posts" / "001")
        (card / "caption.txt").write_text("카드 문구", encoding="utf-8")
        api = FakeInstagram()
        self.run_publish(api, reels=True)
        self.assertTrue((self.root / "posts/r001/published.json").exists())
        self.assertFalse((card / "published.json").exists())
        self.run_publish(api)
        self.assertTrue((card / "published.json").exists())
        self.assertIsNone(self.run_publish(api, date(2027, 1, 4), reels=True))
        self.assertEqual(api.published, 2)

    def test_bad_reel(self):
        reel = self.make_reel((b"ftyp", b"mdat", b"moov"))
        with self.assertRaises(ig.Failure):
            ig.load_posts(self.root)
        (reel / "reel.mp4").unlink()
        with self.assertRaises(ig.Failure):
            ig.load_posts(self.root)

    def test_hold(self):
        (self.folder / "post.json").write_text(json.dumps({"publish_date": "2026-12-26", "hold": True}))
        api = FakeInstagram()
        self.assertIsNone(self.run_publish(api))
        self.assertEqual(api.posts, [])

    def test_check_never_publishes(self):
        api = FakeInstagram()
        ig.run_check(ig.load_posts(self.root), api)
        self.assertEqual(api.published, 0)
        self.assertTrue(api.posts)

    def test_check_only_wanted_posts(self):
        post = {"published": False, "hold": False}
        posts = [dict(post, id="001", date=1, published=True), dict(post, id="002", date=5),
                 dict(post, id="w001", date=3), dict(post, id="w002", date=4, hold=True)]
        for wanted, expected in (("", []), ("next", ["w001"]), ("002", ["002"]),
                                 ("001 w002", []), ("002 next", ["w001", "002"])):
            self.assertEqual([p["id"] for p in ig.posts_to_test(posts, wanted)], expected)

    def test_too_many_hashtags_and_missing_card(self):
        (self.folder / "caption.txt").write_text("#가 #나 #다 #라 #마 #바", encoding="utf-8")
        with self.assertRaises(ig.Failure):
            ig.load_posts(self.root)
        (self.folder / "caption.txt").write_text("문구", encoding="utf-8")
        (self.folder / "card_2.jpg").unlink()
        with self.assertRaises(ig.Failure):
            ig.load_posts(self.root)


if __name__ == "__main__":
    unittest.main()
