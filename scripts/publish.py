"""posts/<오늘 날짜>/ 의 카드를 캐러셀로 발행한다. posted.json이 있으면 건너뛴다."""
import csv
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from ig import ApiError, call, find_account


def wait(base, container):
    for _ in range(30):
        status = call(base, f"{container}?fields=status_code")["status_code"]
        if status == "FINISHED":
            return
        if status in ("ERROR", "EXPIRED"):
            sys.exit(f"이미지 처리 실패: {container} {status}")
        time.sleep(10)
    sys.exit(f"이미지 처리 시간 초과: {container}")


def publish(folder, base, uid, raw):
    images = sorted(folder.glob("[0-9][0-9].jpg"))
    if not 2 <= len(images) <= 10:
        sys.exit(f"{folder}: 이미지는 2~10장이어야 합니다 (현재 {len(images)}장)")
    children = [call(base, f"{uid}/media", image_url=f"{raw}/{p.as_posix()}", is_carousel_item="true")["id"] for p in images]
    for c in children:
        wait(base, c)
    caption = (folder / "caption.txt").read_text(encoding="utf-8").strip()
    parent = call(base, f"{uid}/media", media_type="CAROUSEL", children=",".join(children), caption=caption)["id"]
    wait(base, parent)
    posted = {"id": call(base, f"{uid}/media_publish", creation_id=parent)["id"]}
    done = folder / "posted.json"
    done.write_text(json.dumps(posted))  # 중복 발행을 막기 위해 가장 먼저 기록한다
    try:
        posted["permalink"] = call(base, f"{posted['id']}?fields=permalink")["permalink"]
        done.write_text(json.dumps(posted))
    except (ApiError, KeyError) as e:
        print("게시물 주소 확인 실패:", e)
    print("발행 완료:", folder, posted)


def write_history():
    rows = []
    for done in sorted(Path("posts").glob("*/posted.json")):
        posted = json.loads(done.read_text())
        spec = json.loads((done.parent / "content.json").read_text(encoding="utf-8"))
        cars = " / ".join(c["short"].replace("\n", " ") for c in spec["cards"] if c["type"] == "car")
        rows.append([done.parent.name, cars, posted["id"], posted.get("permalink", "")])
    Path("data").mkdir(exist_ok=True)
    with open("data/history.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["date", "cars", "media_id", "permalink"])
        w.writerows(rows)


def main():
    today = datetime.now(timezone(timedelta(hours=9))).date().isoformat()  # 한국시간
    folder = Path("posts") / today
    if not (folder / "caption.txt").exists():
        print(f"{folder}: 발행할 카드가 없습니다.")
        return
    if (folder / "posted.json").exists():
        print(f"{folder}: 이미 발행했습니다.")
        return
    base, uid = find_account()
    sha = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    try:
        publish(folder, base, uid, f"https://raw.githubusercontent.com/{os.environ['GITHUB_REPOSITORY']}/{sha}")
    except ApiError as e:
        sys.exit(str(e))
    write_history()


if __name__ == "__main__":
    main()
