"""Mailbox provider registry; concrete registration stays in providers.__init__."""
from typing import Optional
from .contracts import MailProvider, MailProviderError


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
