import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import youtube  # noqa: E402

A, B, C, D = (letter * 11 for letter in "ABCD")


def page(*shorts):
    items = [{"richItemRenderer": {"content": {"shortsLockupViewModel": {
        "entityId": f"shorts-shelf-item-{video}",
        "overlayMetadata": {"primaryText": {"content": title}}}}}} for video, title in shorts]
    return f"<script>var ytInitialData = {json.dumps({'contents': items})};</script>"


class YoutubeTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.seen = Path(temp.name) / "seen.json"
        self.seen.write_text(json.dumps([B, A]))
        self.sent = []

    def notify(self, *videos, ok=True):
        with contextlib.redirect_stdout(io.StringIO()):
            return youtube.notify([(v, f"제목 {v[0]} #태그 #사회남") for v in videos], self.seen,
                                  lambda text: ok and not self.sent.append(text))

    def test_parse(self):
        self.assertEqual(youtube.parse_shorts(page((B, "둘"), (A, "하나"))), [(B, "둘"), (A, "하나")])
        for bad in ("<html>로그인</html>", page()):
            with self.assertRaises(ValueError):
                youtube.parse_shorts(bad)

    def test_new_shorts_are_sent_once_oldest_first(self):
        self.notify(D, C, B, A)
        self.assertEqual(self.sent[0], f"[사회남] 유튜브 쇼츠 공개\n제목 C\nhttps://www.youtube.com/shorts/{C}")
        self.assertEqual(len(self.sent), 2)
        self.notify(D, C, B, A)
        self.assertEqual(len(self.sent), 2)

    def test_old_or_unknown_list_is_quiet(self):
        self.notify(B, C)  # B를 지워 오래된 C가 목록 끝에 나타남
        self.notify(D, C)  # 아는 쇼츠가 없음
        self.assertEqual(self.sent, [])

    def test_failed_alert_is_retried(self):
        self.notify(C, B, A, ok=False)
        self.notify(C, B, A)
        self.assertEqual(len(self.sent), 1)


if __name__ == "__main__":
    unittest.main()
