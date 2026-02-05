from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import time
from typing import Tuple
from urllib.error import URLError
from urllib.request import Request, urlopen

# Notes:
# 1) Replace DEFAULT_SECRET with your own random string before release.
# 2) License generation and verification must use the same secret.
# 3) If HUZHU_LICENSE_SECRET is set, it overrides DEFAULT_SECRET.
DEFAULT_SECRET = "zhangyueping"


def _resolve_secret(secret: str | None) -> str:
    if secret:
        return secret
    env = os.getenv("zhangyueping")
    if env:
        return env
    return DEFAULT_SECRET


def _b64_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("utf-8")


def _b64_decode(data: str) -> bytes:
    pad = "=" * ((4 - len(data) % 4) % 4)
    return base64.urlsafe_b64decode(data + pad)


def create_license(expires_at: int, secret: str | None = None, issued_at: int | None = None) -> str:
    secret_val = _resolve_secret(secret)
    payload = {
        "exp": int(expires_at),
        "iat": int(issued_at or time.time()),
    }
    payload_b64 = _b64_encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    sig = hmac.new(secret_val.encode("utf-8"), payload_b64.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"{payload_b64}.{sig}"


def verify_license(key: str, secret: str | None = None) -> Tuple[bool, int, str]:
    if not key:
        return False, 0, "缺少授权密钥"
    if "." not in key:
        return False, 0, "授权密钥格式错误"
    payload_b64, sig = key.split(".", 1)
    secret_val = _resolve_secret(secret)
    expect = hmac.new(secret_val.encode("utf-8"), payload_b64.encode("utf-8"), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expect, sig):
        return False, 0, "授权密钥签名无效"
    try:
        payload = json.loads(_b64_decode(payload_b64).decode("utf-8"))
    except Exception:
        return False, 0, "授权密钥解析失败"
    exp = int(payload.get("exp", 0))
    if exp <= 0:
        return False, 0, "授权密钥缺少过期时间"
    now = int(time.time())
    if now > exp:
        return False, exp, "授权已过期"
    return True, exp, ""


def verify_license_online(
    key: str,
    url: str,
    timeout: int = 5,
) -> Tuple[bool, int, str]:
    if not url:
        return False, 0, "缺少在线校验地址"
    try:
        payload = json.dumps({"license_key": key}).encode("utf-8")
        req = Request(url, data=payload, headers={"Content-Type": "application/json"})
        with urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except (URLError, OSError, ValueError, json.JSONDecodeError) as exc:
        return False, 0, f"在线校验失败: {exc}"
    ok = bool(data.get("ok", False))
    exp = int(data.get("exp", 0) or 0)
    reason = str(data.get("reason", "")) if not ok else ""
    if not ok:
        return False, exp, reason or "在线校验失败"
    if exp <= 0:
        return True, 0, ""
    now = int(time.time())
    if now > exp:
        return False, exp, "授权已过期"
    return True, exp, ""
