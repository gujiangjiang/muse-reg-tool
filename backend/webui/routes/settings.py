"""Domain HTTP endpoints with original paths and response contracts."""
from __future__ import annotations
from backend.mail.contracts import close_provider
from fastapi import APIRouter
from fastapi import HTTPException
from backend.mail.providers import MailProviderError, create_mail_provider, get_provider_class, list_pooled_providers, list_providers
from backend.webui import db
from backend.webui.schemas import SaveMailConfigReq

router = APIRouter()


@router.get("/api/mail/providers")
def api_mail_providers(pooled_only: bool = False):
    return {
        "ok": True,
        "providers": list_pooled_providers() if pooled_only else list_providers(),
        "current": db.get_setting("mail_source", db.DEFAULT_MAIL_SOURCE),
    }


@router.get("/api/settings/mail")
def api_get_mail_config():
    return {"ok": True, "config": db.get_mail_config()}


@router.post("/api/settings/mail")
def api_save_mail_config(req: SaveMailConfigReq):
    try:
        db.save_mail_config(req.model_dump(exclude_none=True))
    except MailProviderError as e:
        raise HTTPException(400, str(e))
    return {"ok": True, "config": db.get_mail_config()}


@router.post("/api/settings/mail/test")
def api_test_mail():
    mail_source = db.get_setting("mail_source", db.DEFAULT_MAIL_SOURCE)
    try:
        provider_cls = get_provider_class(mail_source)
    except MailProviderError as e:
        raise HTTPException(400, str(e))

    if provider_cls.pooled:
        raise HTTPException(
            400,
            f"{provider_cls.display_name} 属于号池类型，导入时自动校验格式，无需单独测试全局连通性",
        )

    provider = None
    try:
        provider = create_mail_provider(mail_source, db.get_mail_settings())
        result = provider.self_test()
    except Exception as e:
        raise HTTPException(500, f"测试失败: {e}")
    finally:
        close_provider(provider)

    if not result.get("ok"):
        raise HTTPException(500, result.get("message") or "连接失败")
    return {"ok": True, "message": result.get("message", "连接成功")}
