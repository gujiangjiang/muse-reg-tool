"""Outlook 邮箱 provider（Graph API + IMAP 双通道）。

从 4 段接码格式（email----password----client_id----refresh_token）出发，
按优先级尝试多种取件方式：
  1. Graph API（HTTP REST，扫 inbox / junkemail / deleteditems）
  2. IMAP XOAUTH2（双服务器轮询 outlook.live.com → outlook.office365.com）
  3. IMAP 密码登录（兜底）

能力：pooled=True（号池 claim / 用完 mark_dead）
      ephemeral=False（地址固定，OpenAI 可能当老号处理）

本实现由旧版 Outlook Provider 拆分整理而来，取件逻辑保留在统一 Provider 接口中。
"""
from __future__ import annotations

import email as _email
import email.utils as _eu
import imaplib
import json
import logging
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from typing import Optional

from .base import ConfigField, MailProvider, register, validate_email

from backend.mail.logging import mail_logger

logger = mail_logger(__name__)

# ──────────────────────── 常量 ────────────────────────

from backend.mail.outlook.constants import (
    TOKEN_ENDPOINTS,
    GRAPH_SCOPE,
    IMAP_SCOPE,
    GRAPH_BASE,
    GRAPH_FOLDERS,
    IMAP_SERVERS,
    _FROM_DOMAINS,
    GRAPH_TOKEN_URL,
    IMAP_HOST,
    _FATAL_IMAP_ERROR_PATTERNS,
)


# 旧常量保留（外部可能 import）


from backend.mail.outlook.errors import (
    FatalOutlookMailError,
    _is_fatal_imap_error,
)


# ──────────────────────── Microsoft OAuth ────────────────────────


from backend.mail.outlook.oauth import (
    _request_access_token,
    get_outlook_access_token,
)


# ──────────────────────── OTP 抽取 ────────────────────────


from backend.mail.outlook.messages import (
    _is_hex_color_context,
    _extract_otp_from_html,
    _check_from_domain,
)


# ──────────────────────── Graph API 取件 ────────────────────────


from backend.mail.outlook.graph import (
    fetch_otp_via_graph,
    _graph_list_messages,
)


# ──────────────────────── IMAP 取件 ────────────────────────


from backend.mail.outlook.imap import (
    fetch_otp_via_imap,
)


# ──────────────────────── MailProvider 适配 ────────────────────────


@register
class OutlookMailProvider(MailProvider):
    """auth_flow / browser_register 通用的 MailProvider 实现。

    构造时直接持有 4 段 outlook 凭证，无 DB / 池子。
    pooled=True 让 auth_flow 在 OpenAI 反欺诈静默拒发 OTP 时 fast-fail，
    外层 register() 自动 claim 下一个号。
    """

    kind = "outlook"
    display_name = "Hotmail / Outlook 接码池"
    pooled = True          # 号是买来的，用完/废了要换下一个
    ephemeral = False      # 地址固定，OpenAI 可能识别为已有账号

    line_segments = 4
    import_hint = "每行一个：email----password----client_id----refresh_token"
    import_placeholder = "xxx@hotmail.com----Pass123----9e5f94bc-xxxx----M.C5xx_xxx"

    config_fields: list[ConfigField] = []   # 凭证来自号池，无全局配置

    def __init__(self, email: str, password: str, client_id: str, refresh_token: str):
        self.email = email
        self.password = password
        self.client_id = client_id
        self.refresh_token = refresh_token
        self.last_persona = None
        self.catch_all_domain = email.split("@", 1)[1]
        self._dead = False

    # ── 构造入口 ─────────────────────────────────────────

    @classmethod
    def from_config(cls, settings: dict, account: Optional[dict] = None):
        if not account:
            raise ValueError("outlook provider 需要从号池 claim 到的 account")
        return cls(
            email=account["email"],
            password=account.get("password", ""),
            client_id=account["client_id"],
            refresh_token=account["refresh_token"],
        )

    @classmethod
    def parse_line(cls, line: str) -> dict:
        """4 段格式：email----password----client_id----refresh_token

        非法行抛 ValueError 说明原因（不返回 None），
        调用方会把原因连同行号报给用户。
        """
        parts = line.split("----")
        if len(parts) != 4:
            raise ValueError(
                f"需要 4 段（email----password----client_id----refresh_token），"
                f"实际 {len(parts)} 段"
            )
        email, password, client_id, refresh = (p.strip() for p in parts)
        validate_email(email)
        if not client_id:
            raise ValueError("client_id 为空")
        if len(refresh) < 20:
            raise ValueError(f"refresh_token 太短（{len(refresh)} 字符，至少 20）")
        return {
            "email": email.lower(),
            "password": password,
            "client_id": client_id,
            "refresh_token": refresh,
            "kind": cls.kind,
        }

    # ── 号池语义 ─────────────────────────────────────────

    @property
    def exhausted(self) -> bool:
        return self._dead

    def mark_dead(self, reason: str = "") -> None:
        logger.warning(f"[mail] outlook {self.email} mark dead: {reason}")
        self._dead = True

    # ── 收发 ────────────────────────────────────────────

    def create_mailbox(self) -> str:
        logger.info(f"[mail] 使用 outlook 账号: {self.email}")
        return self.email

    def wait_for_otp(
        self,
        email_addr: str,
        timeout: int = 120,
        issued_after: Optional[float] = None,
    ) -> str:
        method_timeout = max(1, int(timeout))
        strict_threshold = (issued_after - 5) if issued_after else (time.time() - 5)

        has_oauth = bool(self.client_id and self.refresh_token)
        has_password = bool(self.password)
        graph_error: Exception | None = None

        if has_oauth:
            try:
                logger.info(
                    f"[mail] Graph API 取 OTP -> {email_addr} "
                    f"(timeout={method_timeout}s, IMAP兜底=Y)"
                )
                return fetch_otp_via_graph(
                    self.email,
                    self.refresh_token,
                    self.client_id,
                    deadline=time.time() + method_timeout,
                    threshold_ts=strict_threshold,
                    target_email=email_addr,
                )
            except Exception as e:
                graph_error = e
                logger.warning(
                    f"[mail] Graph 失败 ({type(e).__name__}: {e})，"
                    f"切换 IMAP (timeout={method_timeout}s)"
                )

        logger.info(
            f"[mail] IMAP 取 OTP -> {email_addr} "
            f"(timeout={method_timeout}s, "
            f"xoauth2={'Y' if has_oauth else 'N'} "
            f"password={'Y' if has_password else 'N'})"
        )
        try:
            return fetch_otp_via_imap(
                self.email,
                self.refresh_token,
                self.client_id,
                password=self.password if has_password else "",
                timeout=method_timeout,
                threshold_ts=strict_threshold,
                target_email=email_addr,
            )
        except Exception as e:
            if graph_error is not None:
                logger.warning(
                    f"[mail] IMAP 也失败 ({type(e).__name__}: {e})；"
                    f"Graph 先前错误: {type(graph_error).__name__}: {graph_error}"
                )
            raise
