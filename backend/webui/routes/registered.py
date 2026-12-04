"""Domain HTTP endpoints with original paths and response contracts."""
from __future__ import annotations
from fastapi import APIRouter
import base64
import time
from fastapi import HTTPException, Query
from backend.registration.flow import check_account_live, redeem_registered_account
from backend.webui import db, export_formats
from backend.webui.schemas import CheckLiveReq, RedeemAccountReq, BulkDeleteRegisteredReq, ExportRegisteredReq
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

    base = {
        "ok": True,
        "count": len(rows),
        "filename": fmt.filename,
        "label": fmt.label,
        "mode": fmt.mode,
        "mime": fmt.mime,
        "emails": [(r.get("email") or "") for r in rows],
    }

    if fmt.mode == "download":
        blob = export_formats.render_bytes(rows, fmt)
        return {**base, "b64": base64.b64encode(blob).decode("ascii"), "size": len(blob)}

    return {**base, "text": export_formats.render_text(rows, fmt)}


@router.post("/api/registered/check_live")
def api_check_live(req: CheckLiveReq):
    """用已存 hatch_sess 请求 GET /api/hatch/invite 检测 Muse 账号存活与权限，并可同步提取自有邀请码。"""
    if not req.emails:
        raise HTTPException(400, "emails 不能为空")

    proxy = (req.proxy or "").strip() or None
    checked_at = time.time()
    results = {}
    pooled_new = 0

    for email in req.emails:
        cred = db.get_registered(email)
        if not cred:
            results[email] = {"status": "not_found", "label": "未找到"}
            continue
        try:
            info = check_account_live(
                cred, proxy=proxy, fetch_own_code=req.fetch_own_code
            )
        except Exception as e:
            results[email] = {"status": "error", "label": f"网络错误"}
            logger.warning(f"[check_live] {email} 检测失败: {e}")
            continue

        own = info.get("own_code") or ""
        results[email] = info
        if info["status"] not in ("not_found", "no_session", "error"):
            db.update_live_check(
                email,
                {"status": info["status"], "label": info["label"], "checked_at": checked_at},
                own_code=own,
            )
            if own and req.auto_pool_own_code:
                r_imp = db.import_invite_codes([own], max_uses=30, source=f"check:{email}")
                pooled_new += int(r_imp.get("inserted") or 0)

    return {"ok": True, "results": results, "pooled_new": pooled_new}


@router.post("/api/registered/redeem")
def api_redeem_registered(req: RedeemAccountReq):
    """对已注册但尚未兑换邀请码的账号执行 wake_vm + redeem + scratch_code。"""
    if not req.emails:
        raise HTTPException(400, "emails 不能为空")
    proxy = (req.proxy or "").strip() or None
    mode = (req.redeem_mode or "pool").strip().lower()
    fixed_code = (req.invite_code or "").strip()
    if mode == "single" and not fixed_code:
        raise HTTPException(400, "指定兑换模式下请填写邀请码")

    details = {}
    ok_count = 0
    fail_count = 0
    harvested = []

    for email in req.emails:
        cred = db.get_registered(email)
        if not cred:
            details[email] = {"ok": False, "reason": "not_found"}
            fail_count += 1
            continue

        code = fixed_code if mode == "single" else db.claim_invite_code()
        if not code:
            details[email] = {"ok": False, "reason": "no_available_invite_code"}
            fail_count += 1
            continue

        try:
            res = redeem_registered_account(cred, code, proxy=proxy)
        except Exception as e:
            if mode == "pool":
                db.finish_invite_code(code, False, "network_error")
            details[email] = {"ok": False, "reason": str(e)[:120]}
            fail_count += 1
            continue

        if mode == "pool":
            db.finish_invite_code(code, res["ok"] and res["reason"] == "redeemed", res["reason"])

        if res["ok"]:
            ok_count += 1
            own = res.get("own_code") or ""
            db.update_redemption(
                email,
                status="redeemed",
                used_code=code,
                own_code=own,
                session_token=res.get("session_token") or "",
                vm_id=res.get("vm_id") or "",
            )
            db.mark_done(email)
            if own:
                harvested.append(own)
                if req.auto_pool_own_code:
                    db.import_invite_codes([own], max_uses=30, source=f"redeem:{email}")
            details[email] = {"ok": True, "reason": res["reason"], "own_code": own}
        else:
            fail_count += 1
            details[email] = {"ok": False, "reason": res["reason"]}

    return {
        "ok": True,
        "redeemed": ok_count,
        "failed": fail_count,
        "harvested_codes": harvested,
        "details": details,
    }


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
