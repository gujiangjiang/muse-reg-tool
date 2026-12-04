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
MAX_IMPORT_LINES = 5000
MAX_IMPORT_BYTES = 2 * 1024 * 1024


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


def parse_import_line(line: str, kind: str = "") -> dict:
    """解析一行导入文本，非法抛 ValueError（带原因）。

        kind 指定 → 只用该 provider 解析（推荐，唯一可靠的方式）
        kind 为空 → 按 line_segments 猜（仅当段数唯一时可判定）

    ⚠️ 自动识别有天然局限：Outlook 和 Gmail 都是 4 段格式，
       段数一样，猜不出来。所以 WebUI 必须让用户显式选来源，
       自动识别只当兜底。

    替代 db.parse_lines 里写死的 `if len(parts) != 4: continue`
    —— 那行会把任何非 4 段格式静默丢掉，「导入成功但列表为空」就是它。
    """
    line = (line or "").strip()
    if not line:
        raise ValueError("空行")

    if kind:
        return get_provider_class(kind).parse_line(line)

    seg_count = len(line.split("----"))
    candidates = [
        c for c in _PROVIDERS.values()
        if c.line_segments == seg_count and c.line_segments > 0
    ]
    if not candidates:
        known = sorted({
            c.line_segments for c in _PROVIDERS.values() if c.line_segments > 0
        })
        raise ValueError(
            f"{seg_count} 段格式无法识别（已知的号池格式是 {known} 段）"
        )
    if len(candidates) > 1:
        names = "/".join(c.display_name for c in candidates)
        raise ValueError(
            f"{seg_count} 段格式有多种可能（{names}），请在页面上指定邮箱来源"
        )
    return candidates[0].parse_line(line)


def parse_import_text(text: str, kind: str = "") -> list[dict]:
    """批量解析导入文本，**有一行错就整批拒绝**（抛 ImportValidationError）。

    这是"全对才写"策略：宁可让用户改完重来，也不要写进去一半
    ——写一半的结果是号池里混着不知道哪几个号没进去，对不上账。

    重复邮箱在这一步就查出来，不留给数据库主键冲突。
    """
    # kind 非法是整体性错误，不是某一行的问题 —— 先抛，
    # 免得每一行都报一遍同样的"未知邮箱来源"
    if kind:
        cls = get_provider_class(kind)
        if cls.line_segments <= 0:
            raise MailProviderError(
                f"{cls.display_name} 不支持导入号池（它自己造地址）", fatal=True
            )

    if not isinstance(text, str) or not text.strip():
        raise ImportValidationError([{"line": 0, "error": "导入内容为空"}])
    if len(text.encode("utf-8")) > MAX_IMPORT_BYTES:
        raise ImportValidationError([{"line": 0, "error": "导入内容超过 2 MiB"}])

    # 去 BOM，跳过空行和 # 注释行，但保留原始行号用于报错
    numbered = [
        (n, raw.strip())
        for n, raw in enumerate(text.replace("﻿", "", 1).splitlines(), 1)
        if raw.strip() and not raw.strip().startswith("#")
    ]
    if not numbered:
        raise ImportValidationError([{"line": 0, "error": "没有可导入的内容"}])
    if len(numbered) > MAX_IMPORT_LINES:
        raise ImportValidationError(
            [{"line": 0, "error": f"单次最多导入 {MAX_IMPORT_LINES} 行"}]
        )

    errors: list[dict] = []
    rows: list[dict] = []
    seen: set[str] = set()
    for n, line in numbered:
        try:
            row = parse_import_line(line, kind)
            em = (row.get("email") or "").lower()
            if em in seen:
                raise ValueError(f"邮箱重复: {em}")
            seen.add(em)
            rows.append(row)
        except (ValueError, MailProviderError) as e:
            errors.append({"line": n, "error": str(e)})

    if errors:
        raise ImportValidationError(errors)
    return rows
