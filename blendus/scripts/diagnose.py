"""임시 진단. 공개 로그이므로 이름과 토큰은 찍지 않는다."""
import os, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "sahoenam" / "scripts"))
from instagram import VERSION, ApiError, Instagram

api = Instagram(os.environ["BLENDUS_IG_ACCESS_TOKEN"].strip())
api.base = f"https://graph.facebook.com/{VERSION}"

def names(value):
    if isinstance(value, dict):
        for k, v in value.items():
            if k == "username": yield v
            yield from names(v)
    elif isinstance(value, list):
        for v in value: yield from names(v)

def ask(q):
    path, fields = q
    try:
        r = api.call("GET", path, retry=False, **({"fields": fields} if fields else {}))
    except ApiError as e:
        return f"{path} [{fields}]: {e}"
    if path == "me/permissions":
        return f"{path}: {[(p['permission'], p['status']) for p in r['data']]}"
    data = r.get("data")
    return f"{path} [{fields}]: keys={sorted(r)} n={len(data) if isinstance(data, list) else '-'} usernames={list(names(r))}"

QUERIES = [("me", "id"), ("me", "id,username"), ("me", "instagram_business_account{id,username}"),
    ("me/permissions", ""), ("me/accounts", "id"), ("me/assigned_pages", "instagram_business_account{id,username}"),
    ("me/instagram_accounts", "id,username"), ("me/assigned_instagram_accounts", "id,username"),
    ("me/businesses", "id,instagram_accounts{id,username},owned_instagram_accounts{id,username}"),
    ("17841456229910717", "username")]
with ThreadPoolExecutor(10) as pool:
    for line in pool.map(ask, QUERIES):
        print("진단", line)
