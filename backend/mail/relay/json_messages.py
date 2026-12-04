"""OTP feed, local workbench and generic JSON mailbox parsing."""
import json
import re
from datetime import datetime
from typing import Optional
from .dates import _parse_date, _parse_iso8601
from .html_messages import _BRAND, _html_to_text
from backend.mail.otp_text import extract_otp


def _scan_json(raw: str) -> Optional[list[dict]]:
    """JSON 响应扫描：
    1) 兼容 muse-protocol 标准 OTP 源：`[{"otp": "123456", "time": "<ISO8601>"}, ...]`
    2) 兼容本地 iCloud 4173 OpenAPI：`{"email": "...", "message": {...} | null}`
    3) 通用 JSON 邮件列表扫描（匹配 Muse / Meta 品牌词）

    返回 None 表示不是 JSON 或属于错误响应（继续尝试 HTML）；
    返回 list（含空列表 `[]`）表示已明确识别为有效 JSON 邮件源。
    """
    raw = (raw or "").strip()
    if not raw or raw[0] not in "[{":
        return None
    try:
        data = json.loads(raw)
    except (ValueError, TypeError):
        return None

    # ① muse-protocol OTP 列表源：[{"otp": "123456", "time": "..."}, ...]
    if isinstance(data, list):
        if not data:
            return []
        if any(isinstance(it, dict) and ("otp" in it or "code" in it) and "time" in it for it in data):
            feed_out: list[dict] = []
            for it in data:
                if not isinstance(it, dict):
                    continue
                code = str(it.get("otp") or it.get("code") or "").strip()
                if not re.fullmatch(r"\d{6}", code):
                    continue
                t_raw = str(it.get("time") or "").strip()
                ts = _parse_iso8601(t_raw)
                if ts is None:
                    continue
                feed_out.append({
                    "sender": "muse (OTP 源)",
                    "subject": f"(OTP 源) {code}",
                    "body": code,
                    "date_str": t_raw,
                    "ts": ts,
                    "strict_utc": True,
                    "layout": "otp-feed",
                    "otp": code,
                    "uid": f"{t_raw}:{code}",
                })
            feed_out.sort(key=lambda x: -x["ts"])
            return feed_out

    # ② 本地 4173 iCloud Workbench 接口：{"email": "...", "message": {...} | null}
    if isinstance(data, dict) and "email" in data and "message" in data:
        msg = data.get("message")
        if msg is None:
            return []
        if isinstance(msg, dict):
            sender = str(msg.get("sender") or "")
            subject = str(msg.get("subject") or "")
            body_text = str(msg.get("bodyText") or "")
            preview = str(msg.get("preview") or "")
            body_html = str(msg.get("bodyHtml") or "")
            combined = "\n".join([sender, subject, body_text, preview, _html_to_text(body_html)])
            if not any(b in combined.lower() for b in _BRAND):
                # 当前最新一封不是 Muse/Meta 邮件（例如历史其它平台验证码），明确返回空列表等待新信
                return []
            raw_code = str(msg.get("code") or "").strip()
            code = raw_code if re.fullmatch(r"\d{6}", raw_code) else extract_otp("\r\n\r\n" + combined)
            if not code:
                return []
            recv = str(msg.get("receivedAt") or "")
            ts = _parse_iso8601(recv) if recv else None
            return [{
                "sender": sender or "muse (iCloud 4173)",
                "subject": subject or f"(4173) {code}",
                "body": (body_text or preview)[:500],
                "date_str": recv,
                "ts": ts,
                "strict_utc": ts is not None,
                "layout": "icloud-4173",
                "otp": code,
                "uid": str(msg.get("id") or f"{recv}:{code}"),
            }]

    # ③ 第三方中转站 JSON 空信箱（如 {"messages": []}）
    if isinstance(data, dict) and isinstance(data.get("messages"), list) and len(data["messages"]) == 0:
        return []

    nodes: list[tuple[float, str, dict, bool]] = []

    def walk(o):
        if isinstance(o, dict):
            ts = None
            is_iso = False
            blob = []
            for v in o.values():
                if isinstance(v, str):
                    blob.append(v)
                    if ts is None and len(v) >= 10:
                        has_tz = ("T" in v and ("Z" in v.upper() or "+" in v[10:]))
                        t = _parse_iso8601(v) if "T" in v else _parse_date(v)
                        if t and 1.7e9 < t < 2.2e9:
                            ts = t
                            is_iso = has_tz
                elif isinstance(v, bool):
                    pass
                elif isinstance(v, (int, float)) and 1.7e9 < float(v) < 2.2e9:
                    ts = float(v)
                    is_iso = True
            txt = "\n".join(blob)
            if ts and any(b in txt.lower() for b in _BRAND):
                nodes.append((ts, txt, o, is_iso))
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)

    walk(data)
    nodes.sort(key=lambda x: -x[0])

    out: list[dict] = []
    for ts, txt, node, is_iso in nodes:
        code = extract_otp("\r\n\r\n" + txt)
        if not code:
            continue
        uid = ""
        for k in ("uid", "id", "mid", "message_id", "msg_id"):
            v = node.get(k)
            if v not in (None, ""):
                uid = str(v)
                break
        out.append({
            "sender": "muse (JSON 扫描)",
            "subject": f"(JSON 扫描) {code}",
            "body": txt[:500],
            "date_str": datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M:%S"),
            "ts": ts,
            "strict_utc": is_iso,
            "layout": "scan-json",
            "otp": code,
            "uid": uid,
        })
    return out if out else None
