"""사회남 연재 카드를 인스타그램 sahoenam 계정에 올린다. 표준 라이브러리만 쓴다.

  python3 sahoenam/scripts/instagram.py validate   파일만 점검 (토큰 불필요)
  python3 sahoenam/scripts/instagram.py check      계정을 확인하고 게시 직전 단계까지 시험 (게시하지 않음)
  python3 sahoenam/scripts/instagram.py publish    오늘(한국 시간) 날짜의 회차를 게시
"""
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
KST = timezone(timedelta(hours=9))
USERNAME = "sahoenam"
IG_ID = "17841456229910717"
VERSION = "v27.0"
# Unified/Facebook login 토큰은 앞의 주소, Instagram login 토큰은 뒤의 주소를 쓴다.
HOSTS = ("https://graph.facebook.com", "https://graph.instagram.com")
MAX_CAPTION = 2200
MAX_HASHTAGS = 5
MAX_IMAGE_BYTES = 8 * 1024 * 1024
MAX_VIDEO_BYTES = 95 * 1024 * 1024  # 인스타그램은 300MB, GitHub 파일은 100MB까지


class Failure(Exception):
    """사람이 확인해야 하는 문제. 메시지에 토큰이나 요청 주소를 넣지 않는다."""


class ApiError(Failure):
    def __init__(self, message, transient=False):
        super().__init__(message)
        self.transient = transient


# ---------- 회차 파일 ----------

def jpeg_size(data):
    if data[:2] != b"\xff\xd8":
        raise ValueError("JPEG가 아닙니다")
    i = 2
    while i + 9 < len(data):
        if data[i] != 0xFF:
            raise ValueError("JPEG 구조를 읽을 수 없습니다")
        marker = data[i + 1]
        if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
            return int.from_bytes(data[i + 7:i + 9], "big"), int.from_bytes(data[i + 5:i + 7], "big")
        i += 2 + int.from_bytes(data[i + 2:i + 4], "big")
    raise ValueError("JPEG 크기를 찾을 수 없습니다")


def check_cards(folder):
    """카드 이미지 목록을 순서대로 돌려준다."""
    images = sorted(folder.glob("card_*.jpg"))
    if not 2 <= len(images) <= 10:
        raise ValueError("card_1.jpg부터 카드 2~10장이 필요합니다")
    images = [folder / f"card_{n}.jpg" for n in range(1, len(images) + 1)]
    sizes = set()
    for image in images:
        data = image.read_bytes()
        if len(data) > MAX_IMAGE_BYTES:
            raise ValueError(f"{image.name}이 8MB를 넘습니다")
        sizes.add(jpeg_size(data))
    if len(sizes) != 1:
        raise ValueError("카드 크기가 서로 다릅니다")
    width, height = sizes.pop()
    if not 0.8 <= width / height <= 1.91:
        raise ValueError("카드 비율은 4:5에서 1.91:1 사이여야 합니다")
    return images


def check_reel(video):
    """인스타그램이 받는 MP4인지 본다. 재생 정보(moov)가 영상 데이터(mdat)보다 앞에 있어야 한다."""
    size = video.stat().st_size
    if size > MAX_VIDEO_BYTES:
        raise ValueError(f"{video.name}이 95MB를 넘습니다")
    boxes, at = [], 0
    with video.open("rb") as f:
        while at + 8 <= size and len(boxes) < 50:
            f.seek(at)
            head = f.read(16)
            length, name = int.from_bytes(head[:4], "big"), head[4:8]
            if length == 1:
                length = int.from_bytes(head[8:16], "big")
            boxes.append(name)
            if length < 8:
                break
            at += length
    if boxes[:1] != [b"ftyp"] or b"moov" not in boxes or b"mdat" not in boxes:
        raise ValueError(f"{video.name}이 MP4 영상이 아닙니다")
    if boxes.index(b"moov") > boxes.index(b"mdat"):
        raise ValueError(f"{video.name}은 faststart로 다시 저장해야 합니다")
    return video


def load_posts(root=ROOT):
    posts, errors = [], []
    for folder in sorted(p for p in (root / "posts").iterdir() if p.is_dir()):
        try:
            if not re.fullmatch(r"[wr]?\d{3}", folder.name):
                raise ValueError("폴더 이름은 001(토요일), w001(평일), r001(릴스) 가운데 하나여야 합니다")
            meta = json.loads((folder / "post.json").read_text(encoding="utf-8"))
            caption = (folder / "caption.txt").read_text(encoding="utf-8").strip()
            date = datetime.strptime(meta["publish_date"], "%Y-%m-%d").date()
            if not caption or len(caption) > MAX_CAPTION:
                raise ValueError(f"문구는 1~{MAX_CAPTION}자여야 합니다")
            if len(re.findall(r"#\w+", caption)) > MAX_HASHTAGS:
                raise ValueError(f"해시태그는 {MAX_HASHTAGS}개까지 쓸 수 있습니다")
            reel = folder / "reel.mp4"
            if reel.exists() != folder.name.startswith("r"):
                raise ValueError("reel.mp4는 r001 같은 릴스 폴더에만, 꼭 넣어야 합니다")
            video = check_reel(reel) if reel.exists() else None
            images = [] if video else check_cards(folder)
            posts.append({
                "id": folder.name, "folder": folder, "date": date, "caption": caption,
                "images": images, "video": video, "cover_ms": int(meta.get("cover_ms", 0)),
                "hold": bool(meta.get("hold")),
                "published": (folder / "published.json").exists(),
            })
        except (OSError, ValueError, KeyError) as e:
            errors.append(f"posts/{folder.name}: {type(e).__name__}: {e}")
    seen = {}
    for post in posts:
        # 카드와 릴스는 같은 날 하나씩 올릴 수 있다
        for name, key in (("발행일", (post["date"], bool(post["video"]))), ("문구", post["caption"])):
            if key in seen:
                errors.append(f"posts/{post['id']}: posts/{seen[key]}와 {name}이(가) 같습니다")
            seen[key] = post["id"]
    if errors:
        raise Failure("\n".join(errors))
    return posts


# ---------- 인스타그램 API ----------

class Instagram:
    def __init__(self, token, sleep=time.sleep):
        if not token:
            raise Failure("Secret SAHOENAM_IG_ACCESS_TOKEN이 비어 있습니다.")
        self.token = token
        self.sleep = sleep
        self.base = None

    def _send(self, method, url, params):
        data = None
        if method == "GET":
            url += "?" + urllib.parse.urlencode(params)
        else:
            data = urllib.parse.urlencode(params).encode()
        request = urllib.request.Request(
            url, data=data, method=method, headers={"Authorization": f"Bearer {self.token}"})
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                return json.load(response)
        except urllib.error.HTTPError as e:
            try:
                error = json.load(e)["error"]
            except (ValueError, KeyError, TypeError):
                error = {}
            message = str(error.get("message", "설명 없음")).replace(self.token, "***")
            raise ApiError(
                f"HTTP {e.code}, code {error.get('code')}, subcode {error.get('error_subcode')}: {message}",
                transient=e.code >= 500 or bool(error.get("is_transient"))) from None
        except (urllib.error.URLError, TimeoutError, ConnectionError, ValueError) as e:
            raise ApiError(f"연결 문제: {type(e).__name__}", transient=True) from None

    def call(self, method, path, retry=True, **params):
        for wait in (5, 20, None) if retry else (None,):
            try:
                return self._send(method, f"{self.base}/{path}", params)
            except ApiError as e:
                if wait is None or not e.transient:
                    raise
                self.sleep(wait)

    def verify_account(self):
        """토큰이 sahoenam 계정에 닿는지 확인한다. 아니면 아무것도 게시하지 않는다."""
        problems = []
        for host in HOSTS:
            self.base = f"{host}/{VERSION}"
            path = IG_ID if "facebook" in host else "me"
            try:
                username = self.call("GET", path, fields="username").get("username")
            except ApiError as e:
                problems.append(f"{host}: {e}")
                continue
            if username != USERNAME:
                raise Failure(f"토큰의 계정이 {USERNAME}이 아니라 {username}입니다. 게시하지 않았습니다.")
            return host
        raise Failure("토큰으로 sahoenam 계정을 확인하지 못했습니다. 게시하지 않았습니다.\n" + "\n".join(problems))

    def expiry(self):
        """만료 시각(초)과 확인하지 못한 이유. 0은 만료 없음, None은 확인 불가."""
        try:
            data = self.call("GET", "debug_token", input_token=self.token).get("data", {})
        except ApiError as e:
            return None, str(e)
        return data.get("expires_at"), "응답 항목: " + ", ".join(sorted(data))

    def find_existing(self, caption):
        wanted = " ".join(caption.split())
        recent = self.call("GET", f"{IG_ID}/media", fields="id,caption,permalink", limit=50)
        for media in recent.get("data", []):
            if " ".join((media.get("caption") or "").split()) == wanted:
                return media
        return None

    def wait_ready(self, container, minutes=5):
        for _ in range(minutes * 6):
            status = self.call("GET", container, fields="status_code,status")
            if status.get("status_code") == "FINISHED":
                return
            if status.get("status_code") in ("ERROR", "EXPIRED"):
                raise Failure(f"인스타그램이 파일을 처리하지 못했습니다: {status.get('status')}")
            self.sleep(10)
        raise Failure(f"인스타그램이 {minutes}분 안에 처리하지 못했습니다.")

    def prepare(self, post, image_base):
        if post["video"]:
            reel = self.call("POST", f"{IG_ID}/media", media_type="REELS", caption=post["caption"],
                             video_url=f"{image_base}/sahoenam/posts/{post['id']}/{post['video'].name}",
                             thumb_offset=post["cover_ms"], share_to_feed="true")["id"]
            self.wait_ready(reel, minutes=15)
            return reel
        children = []
        for image in post["images"]:
            url = f"{image_base}/sahoenam/posts/{post['id']}/{image.name}"
            children.append(self.call(
                "POST", f"{IG_ID}/media", image_url=url, is_carousel_item="true")["id"])
        for child in children:
            self.wait_ready(child)
        carousel = self.call("POST", f"{IG_ID}/media", media_type="CAROUSEL",
                             children=",".join(children), caption=post["caption"])["id"]
        self.wait_ready(carousel)
        return carousel

    def publish(self, post, container):
        # 응답만 끊기고 실제로는 올라갔을 수 있어 다시 시도하지 않고 계정에서 찾는다.
        try:
            return self.call("POST", f"{IG_ID}/media_publish", retry=False, creation_id=container)["id"]
        except ApiError as e:
            self.sleep(30)
            existing = self.find_existing(post["caption"])
            if existing:
                return existing["id"]
            raise Failure(f"게시 요청이 실패했습니다: {e}") from None


# ---------- 실행 ----------

def select(posts, today, episode="", reels=False):
    """올릴 회차. 릴스는 매일 있지 않으므로 오늘 편이 없으면 None."""
    if episode:
        chosen = [p for p in posts if p["id"] == episode]
        if not chosen:
            raise Failure(f"posts/{episode} 회차가 없습니다.")
        if chosen[0]["date"] > today:
            raise Failure(f"posts/{episode}의 발행일은 {chosen[0]['date']}입니다. 아직 올리지 않습니다.")
    else:
        chosen = [p for p in posts if p["date"] == today and bool(p["video"]) == reels]
        if not chosen and reels:
            return None
        if not chosen:
            raise Failure(f"발행일이 {today}인 회차가 없습니다. 오늘 카드가 저장소에 들어오지 않았습니다.")
    return chosen[0]


def image_base():
    return "https://raw.githubusercontent.com/{}/{}".format(
        os.environ["GITHUB_REPOSITORY"], os.environ.get("IMAGE_SHA") or os.environ["GITHUB_SHA"])


def posts_to_test(posts, wanted):
    """앱 전체 호출 한도를 아끼려고 필요한 회차만 고른다. next는 가장 먼저 올릴 회차."""
    waiting = sorted((p for p in posts if not p["published"] and not p["hold"]), key=lambda p: p["date"])
    names = set(wanted.split())
    if "next" in names and waiting:
        names.add(waiting[0]["id"])
    return [p for p in waiting if p["id"] in names]


def run_check(posts, api, wanted="next"):
    print(f"계정 확인: {USERNAME} ({api.verify_account()})")
    expires, reason = api.expiry()
    if expires is None:
        print(f"::warning::토큰 만료일을 확인하지 못했습니다. {reason}")
    elif expires == 0:
        print("토큰 만료: 없음")
    else:
        when = datetime.fromtimestamp(expires, KST)
        print(f"토큰 만료: {when:%Y-%m-%d %H:%M} (한국 시간)")
        if expires - time.time() < 14 * 86400:
            print("::warning::토큰이 2주 안에 만료됩니다. 새 토큰으로 Secret을 바꿔야 합니다.")
    for post in posts_to_test(posts, wanted):
        api.prepare(post, image_base())
        kind = "릴스" if post["video"] else f"카드 {len(post['images'])}장"
        print(f"posts/{post['id']}: {kind} 게시 준비 시험 통과 (게시하지 않음)")


def run_publish(posts, api, today, episode="", reels=False):
    post = select(posts, today, episode, reels)
    if not post:
        print(f"발행일이 {today}인 릴스가 없어 건너뜁니다.")
        return None
    if post["published"]:
        print(f"posts/{post['id']}: 이미 올린 회차라 건너뜁니다.")
        return None
    if post["hold"]:
        print(f"posts/{post['id']}: 보류로 표시돼 건너뜁니다.")
        return None
    api.verify_account()
    existing = api.find_existing(post["caption"])
    if existing:
        print("같은 문구의 게시물이 이미 있어 기록만 남깁니다.")
        media_id = existing["id"]
    else:
        media_id = api.publish(post, api.prepare(post, image_base()))
    record = {"media_id": media_id, "recorded_at": datetime.now(KST).isoformat(timespec="seconds")}
    try:
        record["permalink"] = api.call("GET", media_id, fields="permalink").get("permalink")
    except ApiError:
        print("::warning::게시물 주소를 가져오지 못했습니다. 게시는 됐습니다.")
    (post["folder"] / "published.json").write_text(
        json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"posts/{post['id']}: 완료 {record.get('permalink', '')}")
    if os.environ.get("GITHUB_OUTPUT"):  # 텔레그램 알림이 어느 회차인지 알 수 있게 한다
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
            output.write(f"published={post['id']}\n")
    return record


def main(argv):
    command = argv[1] if len(argv) == 2 else ""
    if command not in ("validate", "check", "publish"):
        print(__doc__)
        return 2
    try:
        posts = load_posts()
        print(f"회차 {len(posts)}개 파일 점검 통과")
        if command != "validate":
            api = Instagram(os.environ.get("SAHOENAM_IG_ACCESS_TOKEN", "").strip())
            if command == "check":
                run_check(posts, api, os.environ.get("CHECK_POSTS", "next"))
            else:
                run_publish(posts, api, datetime.now(KST).date(), os.environ.get("EPISODE", "").strip(),
                            os.environ.get("KIND") == "reels")
    except Failure as e:
        for line in str(e).splitlines():
            print(f"::error::{line}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
