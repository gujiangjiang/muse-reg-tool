"""Domain HTTP endpoints with original paths and response contracts."""
from __future__ import annotations
from fastapi import APIRouter
import base64
import time
from fastapi import HTTPException, Query
from backend.registration.flow import check_account_live, redeem_registered_account
from backend.webui import db, export_formats
from backend.webui.schemas import CheckLiveReq, RedeemAccountReq, BulkDeleteRegisteredReq, ExportRegisteredReq
from backend.webui.services import registered as service
import logging
logger = logging.getLogger("webui")

router = APIRouter()


@router.get("/api/registered")
def api_registered(
    limit: int = Query(20, ge=1, le=1000), offset: int = Query(0, ge=0),
    filter: str = "all",
):
    items = db.list_registered(limit=limit, offset=offset, filter_rt=filter)
    total = db.count_registered(filter_rt=filter)
    return {
        "ok": True,
        "items": items,
        "total": total,
        "summary": db.registered_stats(),
    }


@router.get("/api/registered/export/formats")
def api_export_formats():
    return {"ok": True, "formats": export_formats.list_formats()}


@router.post("/api/registered/export")
def api_export_registered(req: ExportRegisteredReq):
    fmt = export_formats.get_format(req.format)
    if fmt is None:
        raise HTTPException(400, f"未知导出格式: {req.format}")

    if req.all:
        rows = db.list_registered_full(limit=100000)
    elif req.emails:
        rows = db.list_registered_by_emails(req.emails)
    else:
        raise HTTPException(400, "需要 emails 或 all=true")

    return service.export_response(rows, fmt, export_formats=export_formats)


@router.post("/api/registered/check_live")
def api_check_live(req: CheckLiveReq):
    """用已存 hatch_sess 请求 GET /api/hatch/invite 检测 Muse 账号存活与权限，并可同步提取自有邀请码。"""
    if not req.emails:
        raise HTTPException(400, "emails 不能为空")

    return service.check_live(req, db=db, check_account_live=check_account_live, logger=logger)


@router.post("/api/registered/redeem")
def api_redeem_registered(req: RedeemAccountReq):
    """对已注册但尚未兑换邀请码的账号执行 wake_vm + redeem + scratch_code。"""
    if not req.emails:
        raise HTTPException(400, "emails 不能为空")
    mode = (req.redeem_mode or "pool").strip().lower()
    fixed_code = (req.invite_code or "").strip()
    if mode == "single" and not fixed_code:
        raise HTTPException(400, "指定兑换模式下请填写邀请码")

    return service.redeem(req, mode=mode, fixed_code=fixed_code, db=db,
                          redeem_registered_account=redeem_registered_account)


@router.get("/api/registered/{email}")
def api_registered_one(email: str):
    row = db.get_registered(email)
    if not row:
        raise HTTPException(404, "not found")
    return {"ok": True, "data": row}


@router.delete("/api/registered/{email}")
def api_delete_registered(email: str):
    if not db.delete_registered(email):
        raise HTTPException(404, "not found")
    return {"ok": True}


@router.post("/api/registered/bulk_delete")
def api_bulk_delete_registered(req: BulkDeleteRegisteredReq):
    if req.all:
        n = db.delete_all_registered()
        return {"ok": True, "deleted": n, "by": "all"}
    if req.emails:
        n = db.delete_registered_by_emails(req.emails)
        return {"ok": True, "deleted": n, "by": "emails"}
    raise HTTPException(400, "需要 emails 或 all=true")
