"""블렌더스 릴스를 인스타그램 blendus_wedding 계정에 올린다. 게시 코드는 sahoenam/scripts를 함께 쓴다.

  python3 blendus/scripts/publish.py validate   파일만 점검 (토큰 불필요)
  python3 blendus/scripts/publish.py check      CHECK_POSTS의 편을 게시 직전 단계까지 시험 (게시하지 않음)
  python3 blendus/scripts/publish.py publish    오늘(한국 시간) 편을 게시. 없으면 그냥 끝난다
  python3 blendus/scripts/publish.py notify     게시 결과를 텔레그램으로 알림
"""
import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent / "sahoenam" / "scripts"))
import instagram as ig  # noqa: E402
import telegram  # noqa: E402

# 계정 확인과 게시가 모두 이 값을 쓰므로 다른 계정에는 올라가지 않는다.
ig.USERNAME = "blendus_wedding"
ig.IG_ID = "17841434605385086"


class Blendus(ig.Instagram):
    def prepare(self, post, image_base):
        reel = self.call("POST", f"{ig.IG_ID}/media", media_type="REELS", caption=post["caption"],
                         video_url=f"{image_base}/blendus/posts/{post['id']}/{post['video'].name}",
                         thumb_offset=post["cover_ms"], share_to_feed="true")["id"]
        self.wait_ready(reel, minutes=15)
        return reel


def load_posts(root=ROOT):
    posts = ig.load_posts(root)
    if any(not p["video"] for p in posts):
        raise ig.Failure("블렌더스는 r001 같은 릴스 폴더만 쓸 수 있습니다")
    return posts


def write_index(root=ROOT):
    """올라간 편의 링크와 곡을 posts/index.json 한 파일에 모은다. 링크로 곡을 찾을 때 쓴다."""
    rows = []
    for record in sorted((root / "posts").glob("r*/published.json")):
        meta = json.loads((record.parent / "post.json").read_text(encoding="utf-8"))
        done = json.loads(record.read_text(encoding="utf-8"))
        rows.append({"id": record.parent.name, "permalink": done.get("permalink"), "song": meta.get("song"),
                     "artist": meta.get("artist"), "title": meta.get("title"), "published": done.get("recorded_at")})
    (root / "posts" / "index.json").write_text(
        json.dumps(rows, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def message(status, episode, posts=ROOT / "posts"):
    text = telegram.result_message(status, episode, posts)
    return text and text.replace("[사회남]", "[블렌더스]").replace(
        "instagram.com/sahoenam/", "instagram.com/blendus_wedding/")


def run_check(posts, api, wanted):
    api.verify_account()
    chosen = ig.posts_to_test(posts, wanted)
    with ThreadPoolExecutor(8) as pool:
        for post, _ in zip(chosen, pool.map(lambda p: api.prepare(p, ig.image_base()), chosen)):
            print(f"posts/{post['id']}: 게시 준비 시험 통과 (게시하지 않음)")


def main(argv):
    command = argv[1] if len(argv) == 2 else ""
    if command not in ("validate", "check", "publish", "notify"):
        print(__doc__)
        return 2
    if command == "notify":
        text = message(os.environ.get("JOB_STATUS", ""), os.environ.get("PUBLISHED", "").strip())
        if text:
            telegram.send(text)
        return 0
    try:
        posts = load_posts()
        print(f"릴스 {len(posts)}개 파일 점검 통과")
        if command != "validate":
            token = os.environ.get("BLENDUS_IG_ACCESS_TOKEN", "").strip()
            if not token:
                raise ig.Failure("Secret BLENDUS_IG_ACCESS_TOKEN이 비어 있습니다.")
            api = Blendus(token)
        if command == "check":
            run_check(posts, api, os.environ.get("CHECK_POSTS", ""))
        elif command == "publish":
            ig.run_publish(posts, api, datetime.now(ig.KST).date(),
                           os.environ.get("EPISODE", "").strip(), reels=True)
            write_index()
    except ig.Failure as e:
        for line in str(e).splitlines():
            print(f"::error::{line}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
