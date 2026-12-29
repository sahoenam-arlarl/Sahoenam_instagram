"""Secret BLENDUS_IG_ACCESS_TOKEN이 blendus_wedding 계정 것인지 확인한다. 읽기만 하고 게시하지 않는다."""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "sahoenam" / "scripts"))
from instagram import HOSTS, VERSION, ApiError, Failure, Instagram  # noqa: E402

USERNAME = "blendus_wedding"


def find_account(api):
    """토큰으로 닿는 계정 가운데 blendus_wedding의 (주소, ID)를 찾는다."""
    problems = []
    for host in HOSTS:
        api.base = f"{host}/{VERSION}"
        try:
            if "facebook" in host:
                pages = api.call("GET", "me/accounts", limit=100,
                                 fields="instagram_business_account{id,username}").get("data", [])
                accounts = [p["instagram_business_account"] for p in pages if "instagram_business_account" in p]
            else:
                me = api.call("GET", "me", fields="user_id,username")
                accounts = [{"id": me.get("user_id"), "username": me.get("username")}]
        except ApiError as e:
            problems.append(f"{host}: {e}")
            continue
        for account in accounts:
            if account.get("username") == USERNAME:
                return host, account["id"]
        problems.append(f"{host}: {USERNAME} 없음 (닿는 계정 {len(accounts)}개)")
    raise Failure("\n".join(problems))


def main():
    token = os.environ.get("BLENDUS_IG_ACCESS_TOKEN", "").strip()
    if not token:
        print("::error::Secret BLENDUS_IG_ACCESS_TOKEN이 비어 있습니다.")
        return 1
    api = Instagram(token)
    try:
        host, ig_id = find_account(api)
        print(f"계정 확인: {USERNAME}, ID {ig_id}, {host}")
        # 게시 권한이 없으면 이 읽기 요청도 거절된다.
        usage = api.call("GET", f"{ig_id}/content_publishing_limit", fields="quota_usage")
        print(f"게시 권한 확인: 최근 24시간 게시 {usage.get('data')}")
    except Failure as e:
        for line in str(e).splitlines():
            print(f"::error::{line}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
