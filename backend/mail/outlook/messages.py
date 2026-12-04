"""Outlook code extraction and sender checks."""
import re
from typing import Optional
from .constants import _FROM_DOMAINS


def _is_hex_color_context(haystack: str, idx: int) -> bool:
    if idx > 0 and haystack[idx - 1] == "#":
        return True
    before = haystack[max(0, idx - 30):idx]
    return bool(re.search(
        r"(?:color|background|bgcolor|fill|stroke)\s*[:=]\s*[\"']?#?\s*$",
        before, re.IGNORECASE,
    ))


def _extract_otp_from_html(body: str) -> Optional[str]:
    for pat in (
        r"(?:code(?:\s*is)?|verification|one[-\s]*time|verify|認証コード|確認コード|コード|代码|验证码|驗證碼)[^\d<>]{0,80}(\d{6})\b",
        r"muse[^\d<>]{0,80}(\d{6})",
        r"meta[^\d<>]{0,80}(\d{6})",
    ):
        for m in re.finditer(pat, body, re.IGNORECASE | re.DOTALL):
            if not _is_hex_color_context(body, m.start(1)):
                return m.group(1)
    for m in re.finditer(r"\b(\d{6})\b", body):
        if not _is_hex_color_context(body, m.start(1)):
            return m.group(1)
    return None


def _check_from_domain(from_str: str) -> bool:
    from_lower = from_str.lower()
    return any(d in from_lower for d in _FROM_DOMAINS)
