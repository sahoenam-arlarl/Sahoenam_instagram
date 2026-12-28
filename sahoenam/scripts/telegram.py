"""사회남 게시 결과를 텔레그램으로 알린다. 봇 토큰은 출력하지 않는다.

  python3 sahoenam/scripts/telegram.py result   게시 결과 알림
  python3 sahoenam/scripts/telegram.py test     테스트 알림
"""
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

POSTS = Path(__file__).resolve().parent.parent / "posts"


def run_url():
    return "{}/{}/actions/runs/{}".format(
        os.environ.get("GITHUB_SERVER_URL", "https://github.com"),
        os.environ["GITHUB_REPOSITORY"], os.environ["GITHUB_RUN_ID"])


def result_message(status, episode, posts=POSTS):
    """보낼 문구. 게시도 실패도 없었으면(이미 올린 회차 등) None."""
    if episode:
        title = json.loads((posts / episode / "post.json").read_text(encoding="utf-8")).get("title", episode)
        record = json.loads((posts / episode / "published.json").read_text(encoding="utf-8"))
        link = record.get("permalink") or "https://www.instagram.com/sahoenam/"
        # w001은 평일 편, r001은 릴스
        label = {"w": title, "r": f"릴스: {title}"}.get(episode[0]) or f"{int(episode)}회 {title}"
        message = f"[사회남] 게시 완료\n{label}\n{link}"
        # 공식 API로는 숨길 수 없어 앱에서 직접 하도록 안내한다
        message += "\n\n좋아요 수 숨기기: 게시물 오른쪽 위 ··· > 좋아요 수 숨기기"
        if status != "success":
            message += f"\n\n게시는 됐지만 기록을 저장하지 못했습니다.\n{run_url()}"
        return message
    if status != "success":
        return f"[사회남] 게시 실패\n원인 보기: {run_url()}"
    return None


def send(text):
    """보냈으면 True. 실패해도 예외를 내지 않는다."""
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat:
        missing = [n for n, v in (("TELEGRAM_BOT_TOKEN", token), ("TELEGRAM_CHAT_ID", chat)) if not v]
        print(f"::warning::텔레그램 Secret이 비어 있습니다: {', '.join(missing)}")
        return False
    data = urllib.parse.urlencode({"chat_id": chat, "text": text}).encode()
    try:
        with urllib.request.urlopen(
                f"https://api.telegram.org/bot{token}/sendMessage", data=data, timeout=20) as response:
            ok = json.load(response).get("ok") is True
        reason = "응답이 ok가 아닙니다"
    except urllib.error.HTTPError as e:
        ok, reason = False, f"HTTP {e.code}"
        try:
            reason += ": " + str(json.load(e).get("description"))
        except (ValueError, AttributeError):
            pass
    except Exception as e:  # 주소에 토큰이 있으므로 예외 내용은 출력하지 않는다
        ok, reason = False, type(e).__name__
    if ok:
        print("텔레그램 알림을 보냈습니다.")
    else:
        print(f"::warning::텔레그램 알림을 보내지 못했습니다. {reason.replace(token, '***')}")
    return ok


def main(argv):
    command = argv[1] if len(argv) == 2 else ""
    if command == "test":
        return 0 if send("[사회남] 테스트 알림입니다. 게시 결과를 여기로 보내드립니다.") else 1
    if command == "result":
        message = result_message(os.environ.get("JOB_STATUS", ""), os.environ.get("PUBLISHED", "").strip())
        if message is None:
            print("새로 올린 회차가 없어 알리지 않습니다.")
        else:
            send(message)
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
