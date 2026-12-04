"""Ordered relay parsing; empty recognized data differs from unknown content."""
import hashlib
import re
import time
from .html_messages import _html_to_text, _scan_html
from .json_messages import _scan_json
from backend.mail.logging import mail_logger
logger = mail_logger("backend.mail.providers.icloud_relay")


_FALLBACK_WARN_INTERVAL = 60.0


_last_fallback_warn = 0.0


def _warn_fallback_once(text: str) -> None:
    """通用扫描一无所获时的告警。"""
    global _last_fallback_warn
    if not re.search(r"muse\.ai|meta\.com|facebookmail", text or "", re.I):
        return
    now = time.time()
    if now - _last_fallback_warn < _FALLBACK_WARN_INTERVAL:
        logger.debug("[icloud_relay] 通用扫描仍未提出码（告警已节流）")
        return
    _last_fallback_warn = now
    logger.warning(
        "⚠️ [icloud_relay] 页面里有 Muse/Meta 字样，但通用扫描没提出验证码 —— "
        "双闸门可能失配，已降级到整页扫描兜底。页面长度=%d", len(text or ""),
    )


def _parse_fallback(text: str) -> list[dict]:
    """应急兜底：HTML 版式未命中双闸门时整页扫描。"""
    body = _html_to_text(text)
    if not body:
        return []
    digest = hashlib.sha1(body.encode("utf-8", "replace")).hexdigest()[:16]
    return [{
        "subject": "(整页扫描兜底)",
        "sender": "muse (fallback: 发件人未知)",
        "body": body,
        "date_str": f"fallback:{digest}",
        "ts": None,
        "layout": "fallback",
    }]


def parse_relay_html(text: str) -> list[dict]:
    """把中转页或 OTP 接口响应解析成邮件列表。"""
    text = text or ""

    msgs = _scan_json(text)
    if msgs is not None:
        return msgs

    msgs = _scan_html(text)
    if msgs:
        return msgs

    _warn_fallback_once(text)
    return _parse_fallback(text)
