import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import telegram  # noqa: E402

ENV = {"GITHUB_REPOSITORY": "o/r", "GITHUB_RUN_ID": "7", "TELEGRAM_BOT_TOKEN": "BOTSECRET", "TELEGRAM_CHAT_ID": "1"}


@mock.patch.dict(os.environ, ENV)
class TelegramTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.posts = Path(temp.name)
        (self.posts / "001").mkdir()
        (self.posts / "001" / "post.json").write_text(json.dumps({"title": "꽃말"}), encoding="utf-8")
        (self.posts / "001" / "published.json").write_text(json.dumps({"permalink": "https://ig/p/1"}))

    def test_messages(self):
        message = telegram.result_message
        done = message("success", "001", self.posts)
        self.assertTrue(done.startswith("[사회남] 게시 완료\n1회 꽃말\nhttps://ig/p/1\n"))
        self.assertIn("좋아요 수 숨기기", done)
        (self.posts / "001").rename(self.posts / "w001")
        self.assertTrue(message("success", "w001", self.posts).startswith("[사회남] 게시 완료\n꽃말\nhttps://ig/p/1\n"))
        (self.posts / "w001").rename(self.posts / "r001")
        self.assertIn("\n릴스: 꽃말\n", message("success", "r001", self.posts))
        (self.posts / "r001").rename(self.posts / "001")
        self.assertIn("actions/runs/7", message("failure", "", self.posts))
        self.assertIn("게시는 됐지만", message("failure", "001", self.posts))
        self.assertIsNone(message("success", "", self.posts))

    def test_send_failure_is_quiet_and_hides_token(self):
        for error in (urllib.error.URLError("BOTSECRET"), ValueError("BOTSECRET"),
                      urllib.error.HTTPError("u/BOTSECRET", 401, "x", {}, io.BytesIO(b'{"description":"no"}'))):
            out = io.StringIO()
            with mock.patch("urllib.request.urlopen", side_effect=error), contextlib.redirect_stdout(out):
                self.assertFalse(telegram.send("x"))
            self.assertNotIn("BOTSECRET", out.getvalue())

    def test_missing_secret(self):
        with mock.patch.dict(os.environ, {"TELEGRAM_CHAT_ID": ""}), contextlib.redirect_stdout(io.StringIO()):
            self.assertFalse(telegram.send("x"))


if __name__ == "__main__":
    unittest.main()
