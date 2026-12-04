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


# ════════════════════════════════════════════════════════════
#  抽象基类
# ════════════════════════════════════════════════════════════


# ════════════════════════════════════════════════════════════
#  注册表 + 工厂
# ════════════════════════════════════════════════════════════

_PROVIDERS: dict[str, type[MailProvider]] = {}


def register(provider_cls: type[MailProvider]) -> type[MailProvider]:
    """注册一个 provider。可直接当装饰器用：

        @register
        class MyMailProvider(MailProvider):
            kind = "my_mail"
    """
    key = (provider_cls.kind or "").strip().lower()
    if not key or key == "base":
        raise ValueError(f"{provider_cls.__name__} 必须定义唯一的 kind")
    if key in _PROVIDERS and _PROVIDERS[key] is not provider_cls:
        raise ValueError(f"kind='{key}' 已被 {_PROVIDERS[key].__name__} 占用")
    _PROVIDERS[key] = provider_cls
    return provider_cls


def get_provider_class(kind: str) -> type[MailProvider]:
    """按 kind 拿 provider 类，未知 kind 抛错（不静默回退）。

    注意：db.save_mail_config 以前用白名单 ("outlook","cf_temp")
    把未知值静默改写成 "outlook"，导致「选了新邮箱保存后跳回微软」。
    这里明确抛错，让问题在第一时间暴露。
    """
    key = (kind or "").strip().lower()
    if key not in _PROVIDERS:
        known = ", ".join(sorted(_PROVIDERS)) or "(空)"
        raise MailProviderError(
            f"未知邮箱来源: '{kind}'（已注册: {known}）", fatal=True
        )
    return _PROVIDERS[key]


def create_mail_provider(
    kind: str,
    settings: dict,
    account: Optional[dict] = None,
) -> MailProvider:
    """registrar 的唯一构造入口，替代原来的 if/else 路由。"""
    return get_provider_class(kind).from_config(settings, account)


def list_providers() -> list[dict]:
    """给 WebUI 用：列出所有已注册 provider 及其能力/配置项。

    前端据此渲染「邮箱来源」下拉框和对应的动态表单，
    加 provider 时前端零改动。
    """
    out = []
    for key in sorted(_PROVIDERS):
        c = _PROVIDERS[key]
        out.append({
            "kind": c.kind,
            "display_name": c.display_name,
            "pooled": c.pooled,
            "ephemeral": c.ephemeral,
            "line_segments": c.line_segments,
            "import_hint": c.import_hint,
            "import_placeholder": c.import_placeholder,
            "config_fields": [f.to_dict() for f in c.config_fields],
        })
    return out


def list_pooled_providers() -> list[dict]:
    """只列出真正走号池的 provider（pooled 且声明了导入格式）。

    导入页的下拉框用这个，免得把 CF 这种"自己造地址"的也列出来
    —— 它压根没有号可导。

    ⚠️ 两个条件都要判，不能只看 line_segments：
       iCloud 中转是 pooled=False（地址在配置页填死），但它把
       parse_line 和 2 段格式先写好了给将来用 —— 只看段数会把它
       误列进导入页，导进去的号永远不会被 claim。
    """
    return [
        p for p in list_providers()
        if p["pooled"] and p["line_segments"] > 0
    ]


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
