"""Instagram API 공통 코드. 토큰은 절대 출력하지 않는다."""
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

USERNAME = "ddo_bmw"  # 이 계정이 아니면 발행하지 않는다
FB, IG = "https://graph.facebook.com/v26.0", "https://graph.instagram.com/v26.0"
TOKEN = os.environ.get("IG_ACCESS_TOKEN", "").strip()


class ApiError(Exception):
    pass


def call(base, path, **params):
    data = urllib.parse.urlencode(params).encode() if params else None
    req = urllib.request.Request(f"{base}/{path}", data=data, headers={"Authorization": f"Bearer {TOKEN}"})
    try:
        with urllib.request.urlopen(req, timeout=60) as res:
            return json.load(res)
    except urllib.error.HTTPError as e:
        body = e.read().decode(errors="replace").replace(TOKEN, "***")[:500]
        raise ApiError(f"{path.split('?')[0]}: {e.code} {body}") from None


def find_account():
    """토큰으로 접근할 수 있는 계정 중 USERNAME을 찾아 (API 주소, 계정 ID)를 돌려준다."""
    if not TOKEN:
        sys.exit("IG_ACCESS_TOKEN 시크릿이 비어 있습니다.")
    seen, errors = [], []
    fixed = os.environ.get("IG_USER_ID", "").strip()
    lookups = [
        (FB, "me/accounts?limit=100&fields=instagram_business_account%7Bid,username%7D",
         lambda r: [p["instagram_business_account"] for p in r.get("data", []) if "instagram_business_account" in p]),
        (IG, "me?fields=user_id,username", lambda r: [{"id": r["user_id"], "username": r["username"]}]),
    ]
    if fixed:
        lookups.insert(0, (FB, f"{fixed}?fields=username", lambda r: [{"id": fixed, "username": r["username"]}]))
    for base, path, read in lookups:
        try:
            accounts = read(call(base, path))
        except ApiError as e:
            errors.append(str(e))
            continue
        for a in accounts:
            if a.get("username", "").lower() == USERNAME:
                return base, a["id"]
            seen.append(a.get("username", "?"))
    sys.exit(f"이 토큰으로 @{USERNAME} 계정을 찾지 못했습니다. 보이는 계정: {seen or '없음'}\n" + "\n".join(errors))
