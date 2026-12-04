"""Existing generic OTP text rules, independent of mailbox transport."""
import re
from typing import Optional


_RE_SPAN_CODE = re.compile(r"<span[^>]*>\s*(\d{6})\s*</span>")


_RE_EMAIL_ADDR = re.compile(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}")


_RE_TS_BOUNDARY = re.compile(r"m=\+\d+\.\d+")


_RE_TS_PARAM = re.compile(r"\bt=\d+\b")


_RE_OTP6 = re.compile(r"(?<!#)(?<!\d)(\d{6})(?!\d)")


def extract_otp(raw: str, code_pattern: Optional[str] = None) -> Optional[str]:
    """从邮件原文提取 6 位 OTP。

    原本 mail_outlook.py 和 mail_cf.py 各写了一份，规则还不完全一样。
    收敛到这里，所有 provider 共用同一套防误判逻辑：

      1. 优先匹配 <span>XXXXXX</span>（HTML 标签包裹的验证码）
      2. 跳过 MIME header（只搜 \\r\\n\\r\\n 之后的 body）
      3. 剔除邮箱地址（避免 user123456@x.com 误判）
      4. 剔除时间戳模式（m=+XXXXXX. 和 t=XXXXXXXXXX）
      5. 剔除 hex 颜色（前缀 # 或紧跟其他数字的不算）
    """
    if not raw:
        return None

    m = _RE_SPAN_CODE.search(raw)
    if m:
        return m.group(1)

    body_start = raw.find("\r\n\r\n")
    text = raw[body_start:] if body_start != -1 else raw

    text = _RE_EMAIL_ADDR.sub("", text)
    text = _RE_TS_BOUNDARY.sub("", text)
    text = _RE_TS_PARAM.sub("", text)

    pattern = re.compile(code_pattern) if code_pattern else _RE_OTP6
    m = pattern.search(text)
    if not m:
        return None
    return m.group(1) if m.groups() else m.group(0)
