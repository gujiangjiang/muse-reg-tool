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


from backend.webui.routes.settings import (
    api_mail_providers,
    api_get_mail_config,
    api_save_mail_config,
    api_test_mail,
    router as _settings_router,
)
app.include_router(_settings_router)


# ════════════════════════ 自动批量调度 ════════════════════════


from backend.webui.routes.auto import (
    api_auto_start,
    api_auto_pause,
    api_auto_resume,
    api_auto_stop,
    api_auto_status,
    api_auto_stream,
    router as _auto_router,
)
app.include_router(_auto_router)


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
