"""Ordered OAuth endpoint fallback."""
import json
import urllib.error
import urllib.parse
import urllib.request
from .constants import TOKEN_ENDPOINTS, IMAP_SCOPE
from .errors import FatalOutlookMailError


def _request_access_token(refresh_token: str, client_id: str, scope: str) -> dict:
    """尝试多个 token endpoint 换 access_token，返回完整 JSON dict。"""
    last_error = ""
    for endpoint in TOKEN_ENDPOINTS:
        try:
            body = urllib.parse.urlencode({
                "grant_type": "refresh_token",
                "refresh_token": refresh_token,
                "client_id": client_id,
                "scope": scope,
            }).encode()
            req = urllib.request.Request(endpoint, data=body)
            with urllib.request.urlopen(req, timeout=15) as resp:
                data = json.loads(resp.read())
            if data.get("access_token"):
                return data
            last_error = f"no access_token from {endpoint}"
        except urllib.error.HTTPError as e:
            text = e.read().decode("utf-8", errors="replace")[:300]
            last_error = f"HTTP {e.code} {endpoint}: {text}"
            if e.code in (400, 401, 403):
                continue
            raise
        except Exception as e:
            last_error = f"{endpoint}: {e}"
            continue
    raise FatalOutlookMailError(f"token 获取失败 (scope={scope}): {last_error}")


def get_outlook_access_token(refresh_token: str, client_id: str) -> dict:
    """兼容旧调用：用 IMAP scope 换 token。"""
    return _request_access_token(refresh_token, client_id, IMAP_SCOPE)
