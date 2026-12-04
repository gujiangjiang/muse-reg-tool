"""邮箱 Provider 抽象层 —— 加新邮箱只改这一个目录。

设计目标：
    加一种新邮箱 = 新建 1 个文件 + 注册表加 1 行，核心库（auth_flow /
    registrar / db / app / auto_loop）一行不动。

对照参考：本项目 sms_provider.py 的 BaseSmsProvider + create_sms_provider
    已经是这个模式，加接码平台只要 2 处改动。邮箱这块补齐同款。

────────────────────────────────────────────────────────────
两个正交的能力维度（务必分清，混用会踩坑）
────────────────────────────────────────────────────────────

    pooled     号是"买来的、有限的、废了要换下一个"
               → 决定 auth_flow 的 fast-fail / mark_dead 行为
               → 决定 registrar 要不要 claim / mark_done / release

    ephemeral  地址是不是"每次都新造一个"
               → 决定 OpenAI 把它当新号还是老号
               → ephemeral=False 的固定地址可能被路由到
                 page_type='login_password'，需要密码才能过

    这两个维度是独立的，四种组合都真实存在：

        provider            pooled  ephemeral   说明
        ─────────────────── ─────── ─────────  ──────────────────────
        Outlook 接码池        True    False     导入一批固定号，用完换
        CF catch-all         False   True      自己造随机地址，无限
        Gmail / 通用 IMAP     True    False     同 Outlook
        iCloud relay 中转     False   False     固定地址但无密码 ⚠️

    ⚠️ 最后一行是上次 iCloud 失败的根因：pooled=False 让它避开了号池逻辑，
       但 ephemeral=False 意味着 OpenAI 会当老号处理 → 要密码 → 401。
       只用单个 pooled 属性表达不了这个差异，所以拆成两个。
"""
from __future__ import annotations

import re
from abc import ABC, abstractmethod
from typing import Any, Callable, Optional


# ════════════════════════════════════════════════════════════
#  异常类型
# ════════════════════════════════════════════════════════════

from backend.mail.contracts import (
    MailProviderError,
    ImportValidationError,
    ConfigField,
    MailProvider,
)


# 单次导入上限（防止误粘贴整个文件把 UI 卡死）
from backend.mail.importing import (
    MAX_IMPORT_LINES,
    MAX_IMPORT_BYTES,
    parse_import_line,
    parse_import_text,
)


# ════════════════════════════════════════════════════════════
#  配置字段自描述（供 WebUI 动态渲染表单）
# ════════════════════════════════════════════════════════════


# ════════════════════════════════════════════════════════════
#  共享工具：OTP 提取
# ════════════════════════════════════════════════════════════

from backend.mail.otp_text import (
    _RE_SPAN_CODE,
    _RE_EMAIL_ADDR,
    _RE_TS_BOUNDARY,
    _RE_TS_PARAM,
    _RE_OTP6,
    extract_otp,
)


# ════════════════════════════════════════════════════════════
#  抽象基类
# ════════════════════════════════════════════════════════════


# ════════════════════════════════════════════════════════════
#  注册表 + 工厂
# ════════════════════════════════════════════════════════════

from backend.mail.registry import (
    _PROVIDERS,
    register,
    get_provider_class,
    create_mail_provider,
    list_providers,
    list_pooled_providers,
)


from backend.mail.validation import (
    validate_email,
)
