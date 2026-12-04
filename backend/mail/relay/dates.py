"""Relay date formats and their original timezone rules."""
import re
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Optional


def _parse_date(s: str) -> Optional[float]:
    """把中转页的时间字符串解析成 epoch 秒，两种版式都认。

    版式 A '2026-08-04 09:19:36' —— 没写时区，实测是**本机时区**的墙上时间
        （页面 09:19:36 对应邮件正文里的 EDT 9:19 PM，差 12h，
          说明它就是按服务器本地时区渲染的），按 naive 本地时间解析。

    版式 B 'Tue, 04 Aug 2026 06:29:52 +0000' —— 标准 RFC2822，**带时区**，
        用 email.utils 解析，直接得到正确的绝对时间。有的还带
        ' (UTC)' 后缀，parsedate_to_datetime 处理不了，先削掉。

    解析不出来返回 None —— 调用方会退化成"不做时间过滤"，
    宁可多读一封也不要因为解析失败漏掉验证码。
    """
    s = (s or "").strip()
    if not s:
        return None

    # 版式 B：有星期几或月份缩写 → 走 RFC2822
    if "," in s or re.search(r"\b[A-Z][a-z]{2}\b", s):
        cleaned = re.sub(r"\s*\([A-Za-z]+\)\s*$", "", s)     # 去掉 ' (UTC)'
        try:
            dt = parsedate_to_datetime(cleaned)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt.timestamp()
        except (TypeError, ValueError):
            pass

    # 版式 A：naive 本地时间
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y/%m/%d %H:%M:%S"):
        try:
            return datetime.strptime(s, fmt).timestamp()
        except ValueError:
            continue
    return None


def _parse_iso8601(s: str) -> Optional[float]:
    """'2026-08-07T01:38:25.000Z' -> epoch 秒。

    带 Z 的绝对时间，不用猜时区 —— 这是 JSON 接口相对 HTML 版式最大的好处。
    解析不出来退回通用的 _parse_date，别为一个格式微调就把时间窗整个丢掉。
    """
    s = (s or "").strip()
    if not s:
        return None
    try:
        dt = datetime.fromisoformat(s.replace("Z", "+00:00").replace("z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.timestamp()
    except ValueError:
        return _parse_date(s)
