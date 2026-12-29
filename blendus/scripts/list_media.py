"""blendus_wedding에 올라가 있는 게시물의 링크, 게시일, 문구를 한 줄에 하나씩 JSON으로 찍는다. 읽기만 한다."""
import json
import os
import sys

import publish as pb


def main():
    api = pb.Blendus(os.environ.get("BLENDUS_IG_ACCESS_TOKEN", "").strip())
    try:
        api.verify_account()
        total = api.call("GET", pb.ig.IG_ID, fields="media_count").get("media_count")
        count, after = 0, {}
        while True:
            page = api.call("GET", f"{pb.ig.IG_ID}/media", limit=100,
                            fields="permalink,timestamp,media_type,media_product_type,caption", **after)
            for media in page.get("data", []):
                count += 1
                print("MEDIA " + json.dumps(media, ensure_ascii=False))
            paging = page.get("paging", {})
            if not paging.get("next"):
                break
            after = {"after": paging["cursors"]["after"]}
        print(f"목록 {count}개, 계정에 표시된 게시물 {total}개")
    except pb.ig.Failure as e:
        print(f"::error::{e}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
