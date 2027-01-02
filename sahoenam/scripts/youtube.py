"""사회남 유튜브 채널에 새 쇼츠가 공개되면 텔레그램으로 알린다.

사용법: python3 youtube.py check|notify
  check   채널을 읽고 새 쇼츠를 출력만 한다. 알리지도 기록하지도 않는다.
  notify  새 쇼츠를 알리고 youtube_seen.json에 기록한다.
"""
import json
import os
import re
import sys
import time
import urllib.request
from pathlib import Path

import telegram

CHANNEL = "https://www.youtube.com/@Sahoenam/shorts"
SEEN = Path(__file__).resolve().parent.parent / "youtube_seen.json"
MAX_ALERTS = 5


def parse_shorts(page):
    """쇼츠 탭에 보이는 (영상 번호, 제목) 목록. 최근에 공개된 것이 앞에 온다."""
    data = re.search(r"var ytInitialData = (\{.*?\});</script>", page, re.S)
    if not data:
        raise ValueError("쇼츠 목록이 없는 화면입니다")
    shorts = []

    def walk(node):
        if isinstance(node, dict):
            item = node.get("shortsLockupViewModel")
            if item:
                video = item["entityId"].removeprefix("shorts-shelf-item-")
                shorts.append((video, item["overlayMetadata"]["primaryText"]["content"]))
                return
            node = node.values()
        elif not isinstance(node, list):
            return
        for child in node:
            walk(child)

    walk(json.loads(data[1]))
    if not shorts or not all(re.fullmatch(r"[\w-]{11}", video) for video, _ in shorts):
        raise ValueError("쇼츠 목록을 읽지 못했습니다")
    return shorts


def fetch_shorts(sleep=time.sleep):
    request = urllib.request.Request(CHANNEL, headers={"Accept-Language": "ko", "User-Agent": "Mozilla/5.0"})
    for wait in (20, 60, None):
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                return parse_shorts(response.read().decode("utf-8"))
        except (OSError, ValueError, KeyError, TypeError) as e:
            if wait is None:
                raise RuntimeError(f"{type(e).__name__}: {e}") from None
            sleep(wait)


def new_shorts(shorts, seen):
    """이미 아는 쇼츠보다 앞에 있는 것만 새 쇼츠다.

    예전 영상이 지워져 목록 끝에 더 오래된 영상이 나타나도 알리지 않는다.
    아는 쇼츠가 하나도 없으면 기준이 없으므로 알리지 않는다.
    """
    for index, (video, _) in enumerate(shorts):
        if video in seen:
            return shorts[:index]
    return []


def message(video, title):
    title = re.sub(r"(\s*#\S+)+\s*$", "", title) or title
    return f"[사회남] 유튜브 쇼츠 공개\n{title}\nhttps://www.youtube.com/shorts/{video}"


def notify(shorts, path=SEEN, send=telegram.send):
    seen = json.loads(path.read_text(encoding="utf-8"))
    new = new_shorts(shorts, seen)
    sent = []
    for video, title in reversed(new[:MAX_ALERTS]):  # 먼저 공개된 것부터
        if not send(message(video, title)):
            break  # 보내지 못한 것은 기록하지 않아 다음 실행에서 다시 알린다
        sent.insert(0, video)
    if sent:
        known = [video for video, _ in shorts if video in seen or video in sent]
        path.write_text(json.dumps(known, indent=0) + "\n", encoding="utf-8")
    print(f"새 쇼츠 {len(new)}개, 알림 {len(sent)}개")
    return sent


def main(argv):
    command = argv[1] if len(argv) == 2 else ""
    if command not in ("check", "notify"):
        print(__doc__)
        return 2
    try:
        shorts = fetch_shorts()
    except RuntimeError as e:
        # 잠깐의 오류로 매시간 실패 메일이 가지 않게, 하루 마지막 실행에서만 실패로 알린다
        strict = command == "check" or os.environ.get("STRICT") == "true"
        print(f"::{'error' if strict else 'warning'}::유튜브 채널을 읽지 못했습니다. {e}")
        return 1 if strict else 0
    print(f"공개된 쇼츠 {len(shorts)}개 확인. 최근: {shorts[0][1]}")
    if command == "check":
        for video, title in new_shorts(shorts, json.loads(SEEN.read_text(encoding="utf-8"))):
            print("알릴 쇼츠:", message(video, title))
    else:
        notify(shorts)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
