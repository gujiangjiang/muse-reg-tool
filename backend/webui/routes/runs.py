"""Domain HTTP endpoints with original paths and response contracts."""
from __future__ import annotations
from fastapi import APIRouter
import json
import time
from fastapi import HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from backend.mail.providers import MailProviderError, get_provider_class
from backend.webui.streams import HEARTBEAT, SSE_HEADERS, queue_messages
from backend.webui import db, registrar
from backend.webui.schemas import RegisterReq, VerificationReq
import logging
logger = logging.getLogger("webui")

router = APIRouter()


@router.post("/api/register")
def api_register(req: RegisterReq):
    mail_source = db.get_setting("mail_source", db.DEFAULT_MAIL_SOURCE)
    provider_cls = None
    if req.email_mode != "custom":
        try:
            provider_cls = get_provider_class(mail_source)
        except MailProviderError as e:
            raise HTTPException(400, str(e))

    if req.email_mode == "custom":
        account = {"email": req.email, "kind": "manual"}
    elif not provider_cls.pooled:
        if req.otp_mode == "manual":
            raise HTTPException(400, "临时邮箱自动创建模式请使用自动收码，或切换为自定义邮箱")
        account = {
            "email": f"{mail_source}_placeholder_{int(time.time())}@placeholder.local",
            "password": "",
            "client_id": "",
            "refresh_token": "",
            "relay_url": "",
            "kind": mail_source,
        }
    elif req.email:
        account = db.claim_account(req.email)
        if not account:
            raise HTTPException(400, f"邮箱 {req.email} 不可用（不存在 / 正在使用 / 已完成）")
        if (account.get("kind") or db.DEFAULT_MAIL_SOURCE) != mail_source:
            db.release_unused(account["email"])
            raise HTTPException(
                400,
                f"{req.email} 是 {account.get('kind')} 类型，当前邮箱来源设为 {mail_source}，请先切换邮箱来源",
            )
    else:
        account = db.claim_next(kind=mail_source)
        if not account:
            raise HTTPException(
                400,
                f"号池中没有可用的 {provider_cls.display_name} 邮箱；请先去「导入邮箱」添加",
            )

    options = req.model_dump()
    options["mail_source"] = mail_source
    options["interactive"] = True
    run_id = registrar.start_registration(account, options)
    logger.info(f"[run] {run_id} -> {account['email']} (mail_source={mail_source})")
    return {"ok": True, "run_id": run_id, "email": account["email"]}


@router.get("/api/runs/{run_id}/state")
def api_run_state(run_id: str):
    run = db.get_run(run_id)
    if run is None:
        raise HTTPException(404, "任务不存在")
    verification = registrar.get_verification(run_id)
    if run["status"] == "running" and registrar.get_run_queue(run_id) is None:
        return {"ok": True, "run_id": run_id, "email": run["email"], "status": "interrupted",
                "verification": None, "result": {"email": run["email"],
                "error": "任务已中断或服务已重启，请重新开始单次注册", "category": "interrupted"}}
    result = None
    registered = db.get_registered(run["email"]) if run["status"] != "running" else None
    if run["status"] == "done" and registered:
        result = {key: registered.get(key) for key in (
            "email", "status", "stage", "account_id", "own_code", "used_invite_code", "ip", "last_error",
        )}
        result["session_token_len"] = len(registered.get("session_token") or "")
        result["access_token_len"] = len(registered.get("access_token") or "")
    elif run["status"] != "running":
        result = {"email": run["email"], "error": run["error"] or "任务已结束",
                  "category": run["error_category"], "stage": run["stage"],
                  "registered": bool(registered)}
    return {"ok": True, "run_id": run_id, "email": run["email"], "status": run["status"],
            "verification": verification.snapshot() if verification else None, "result": result}


@router.post("/api/runs/{run_id}/verification")
def api_submit_verification(run_id: str, req: VerificationReq):
    verification = registrar.get_verification(run_id)
    if verification is None:
        raise HTTPException(409, "任务已结束或当前不接受人工验证")
    try:
        verification.submit(**req.model_dump())
    except registrar.VerificationConflict as exc:
        raise HTTPException(409, str(exc))
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    return {"ok": True}


@router.post("/api/runs/{run_id}/cancel-verification")
def api_cancel_verification(run_id: str):
    verification = registrar.get_verification(run_id)
    if verification is None:
        raise HTTPException(409, "任务已结束或当前不接受人工验证")
    try:
        verification.cancel()
    except registrar.VerificationConflict as exc:
        raise HTTPException(409, str(exc))
    return {"ok": True}


@router.get("/api/runs/{run_id}/stream")
async def api_stream(run_id: str, request: Request):
    history = registrar.get_run_queue(run_id)
    if history is None:
        raise HTTPException(404, "run_id not found or finished")
    messages = history.subscribe() if hasattr(history, "subscribe") else history

    async def event_gen():
        async for msg in queue_messages(messages, request, heartbeat=15):
            if msg is HEARTBEAT or msg == "":
                yield ": heartbeat\n\n"
            elif msg is None:
                yield "event: end\ndata: {}\n\n"
            elif msg.startswith("__EVENT__:"):
                yield f"event: status\ndata: {msg[len('__EVENT__:'):]}\n\n"
            else:
                yield f"event: log\ndata: {json.dumps({'line': msg}, ensure_ascii=False)}\n\n"

    return StreamingResponse(event_gen(), media_type="text/event-stream", headers=SSE_HEADERS)


@router.get("/api/runs")
def api_runs(limit: int = Query(50, ge=1, le=1000)):
    return {"ok": True, "items": db.list_runs(limit=limit)}
