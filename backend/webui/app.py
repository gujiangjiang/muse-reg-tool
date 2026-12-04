"""Muse Reg Tool FastAPI 主服务（默认监听 127.0.0.1:8766）。"""
from __future__ import annotations

import asyncio
import base64
import json
import logging
import queue
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Literal, Optional

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, model_validator

from backend.registration.flow import check_account_live, redeem_registered_account  # noqa: E402
from backend.integrations.icloud import sync_icloud_to_muse  # noqa: E402
from backend.mail.providers import (  # noqa: E402
    ImportValidationError,
    MailProviderError,
    create_mail_provider,
    get_provider_class,
    list_pooled_providers,
    list_providers,
    validate_email,
)

from .streams import HEARTBEAT, SSE_HEADERS, queue_messages
from . import db, export_formats, registrar  # noqa: E402
from .auto_loop import CONTROLLER as AUTO_LOOP  # noqa: E402

try:
    _released = db.release_stale_in_use(stale_seconds=1800)
    if _released > 0:
        logging.getLogger("webui").info(f"[startup] 释放 {_released} 个卡死的 in_use 邮箱")
except Exception as _e:
    logging.getLogger("webui").warning(f"[startup] release_stale 失败: {_e}")

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("webui")

from backend.paths import FRONTEND_DIST  # noqa: E402

STATIC_DIR = FRONTEND_DIST

app = FastAPI(title="Muse Reg Tool", docs_url=None, redoc_url=None)


# ════════════════════════ 请求模型 ════════════════════════


from backend.webui.schemas import (
    ImportReq,
    SyncLocalIcloudReq,
    RegisterReq,
    VerificationReq,
    AutoLoopStartReq,
    InviteImportReq,
    InviteBulkDeleteReq,
    InviteResetReq,
    CheckLiveReq,
    RedeemAccountReq,
    BulkDeleteReq,
    BulkResetReq,
    ProxyTestReq,
    BulkDeleteRegisteredReq,
    ExportRegisteredReq,
    SaveMailConfigReq,
)


# ════════════════════════ 统计与健康检查 ════════════════════════


from backend.webui.routes.system import (
    health,
    api_stats,
    router as _system_router,
)
app.include_router(_system_router)


# ════════════════════════ 邮箱池管理 ════════════════════════


from backend.webui.routes.accounts import (
    api_import,
    api_import_icloud_local,
    api_accounts,
    api_delete_account,
    api_bulk_delete,
    api_reset_failed,
    api_reset_account,
    api_bulk_reset,
    api_release_stale,
    router as _accounts_router,
)
app.include_router(_accounts_router)


# ════════════════════════ 邀请码池管理 ════════════════════════


from backend.webui.routes.invites import (
    api_list_invites,
    api_invite_stats,
    api_import_invites,
    api_delete_invites,
    api_reset_invites,
    router as _invites_router,
)
app.include_router(_invites_router)


# ════════════════════════ 代理连通性测试 ════════════════════════


from backend.webui.routes.proxy import (
    api_proxy_test,
    router as _proxy_router,
)
app.include_router(_proxy_router)


# ════════════════════════ 单次注册与 SSE 流 ════════════════════════


from backend.webui.routes.runs import (
    api_register,
    api_run_state,
    api_submit_verification,
    api_cancel_verification,
    api_stream,
    api_runs,
    router as _runs_router,
)
app.include_router(_runs_router)


# ════════════════════════ 注册结果、测活、补兑与导出 ════════════════════════


from backend.webui.routes.registered import (
    api_registered,
    api_export_formats,
    api_export_registered,
    api_check_live,
    api_redeem_registered,
    api_registered_one,
    api_delete_registered,
    api_bulk_delete_registered,
    router as _registered_router,
)
app.include_router(_registered_router)


# ════════════════════════ 邮箱来源配置 ════════════════════════


@app.get("/api/mail/providers")
def api_mail_providers(pooled_only: bool = False):
    return {
        "ok": True,
        "providers": list_pooled_providers() if pooled_only else list_providers(),
        "current": db.get_setting("mail_source", db.DEFAULT_MAIL_SOURCE),
    }


@app.get("/api/settings/mail")
def api_get_mail_config():
    return {"ok": True, "config": db.get_mail_config()}


@app.post("/api/settings/mail")
def api_save_mail_config(req: SaveMailConfigReq):
    try:
        db.save_mail_config(req.model_dump(exclude_none=True))
    except MailProviderError as e:
        raise HTTPException(400, str(e))
    return {"ok": True, "config": db.get_mail_config()}


@app.post("/api/settings/mail/test")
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

    try:
        provider = create_mail_provider(mail_source, db.get_mail_settings())
        result = provider.self_test()
    except Exception as e:
        raise HTTPException(500, f"测试失败: {e}")

    if not result.get("ok"):
        raise HTTPException(500, result.get("message") or "连接失败")
    return {"ok": True, "message": result.get("message", "连接成功")}


# ════════════════════════ 自动批量调度 ════════════════════════


@app.post("/api/auto/start")
def api_auto_start(req: AutoLoopStartReq):
    res = AUTO_LOOP.start(req.model_dump())
    if not res.get("ok"):
        raise HTTPException(400, res.get("error", "启动失败"))
    return res


@app.post("/api/auto/pause")
def api_auto_pause():
    res = AUTO_LOOP.pause()
    if not res.get("ok"):
        raise HTTPException(400, res.get("error", "暂停失败"))
    return res


@app.post("/api/auto/resume")
def api_auto_resume():
    res = AUTO_LOOP.resume()
    if not res.get("ok"):
        raise HTTPException(400, res.get("error", "恢复失败"))
    return res


@app.post("/api/auto/stop")
def api_auto_stop():
    res = AUTO_LOOP.stop()
    if not res.get("ok"):
        raise HTTPException(400, res.get("error", "停止失败"))
    return res


@app.get("/api/auto/status")
def api_auto_status():
    return {"ok": True, **AUTO_LOOP.status()}


@app.get("/api/auto/stream")
async def api_auto_stream(request: Request):
    q = AUTO_LOOP.subscribe()

    async def gen():
        try:
            async for msg in queue_messages(q, request, heartbeat=30):
                if msg is HEARTBEAT:
                    yield ": heartbeat\n\n"
                elif msg is not None:
                    kind = msg.get("kind", "state")
                    data = msg.get("data", {})
                    yield f"event: {kind}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"
        finally:
            AUTO_LOOP.unsubscribe(q)

    return StreamingResponse(gen(), media_type="text/event-stream", headers=SSE_HEADERS)


# ════════════════════════ 静态资源 ════════════════════════


@app.get("/")
def root():
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/service-worker.js", include_in_schema=False)
def service_worker():
    return FileResponse(
        STATIC_DIR / "service-worker.js",
        media_type="application/javascript",
        headers={"Service-Worker-Allowed": "/"},
    )


app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("backend.webui.app:app", host="127.0.0.1", port=8766, reload=False)
