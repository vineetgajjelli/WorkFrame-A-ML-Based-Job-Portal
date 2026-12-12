import base64
import hashlib
import hmac
import json
import os
import struct
import time
from django.conf import settings
from django.core.cache import cache


def verify_admin_code(user, code):
    if user.role != "admin" or settings.DEMO_MODE:
        return True
    if not isinstance(code, str) or len(code) != 6 or not code.isascii() or not code.isdigit():
        return False
    raw_secret = json.loads(os.getenv("ADMIN_TOTP_SECRETS", "{}")).get(user.email)
    if not raw_secret:
        return False
    try:
        secret = base64.b32decode(raw_secret.upper() + "=" * (-len(raw_secret) % 8))
    except ValueError:
        return False
    if len(secret) < 20:
        return False
    bucket = int(time.time()) // 30
    for step in range(bucket - 1, bucket + 2):
        digest = hmac.new(secret, struct.pack(">Q", step), hashlib.sha1).digest()
        offset = digest[-1] & 15
        number = (struct.unpack(">I", digest[offset:offset + 4])[0] & 0x7fffffff) % 1000000
        if hmac.compare_digest(code, f"{number:06d}"):
            return cache.add(f"admin-mfa:{user.pk}:{step}", 1, timeout=105)
    return False
