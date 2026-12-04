"""بررسی امضای initData تلگرام تا کسی خودش را جای دیگری جا نزند."""
import hashlib
import hmac
import json
import time
from urllib.parse import parse_qsl


def verify(init_data: str, token: str, max_age: int = 86400):
    data = dict(parse_qsl(init_data))
    got = data.pop("hash", "")
    check = "\n".join(f"{k}={v}" for k, v in sorted(data.items()))
    secret = hmac.new(b"WebAppData", token.encode(), hashlib.sha256).digest()
    want = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(got.encode(), want.encode()):
        return None
    if time.time() - int(data.get("auth_date", 0)) > max_age:
        return None
    return json.loads(data["user"])
