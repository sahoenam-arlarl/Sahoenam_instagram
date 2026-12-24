"""토큰 점검용. 읽기만 하고 아무것도 발행하지 않는다."""
from ig import USERNAME, ApiError, call, find_account
import sys

base, uid = find_account()
try:
    print("발행 한도:", call(base, f"{uid}/content_publishing_limit"))
except ApiError as e:
    sys.exit(f"@{USERNAME} 계정은 찾았지만 발행 권한을 확인하지 못했습니다.\n{e}")
print(f"성공: @{USERNAME} 에 연결되었습니다.")
