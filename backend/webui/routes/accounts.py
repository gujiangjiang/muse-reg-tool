"""Domain HTTP endpoints with original paths and response contracts."""
from __future__ import annotations
from fastapi import APIRouter
from fastapi import HTTPException, Query
from fastapi.responses import JSONResponse
from backend.integrations.icloud import sync_icloud_to_muse
from backend.mail.providers import ImportValidationError, MailProviderError
from backend.webui import db
from backend.webui.schemas import ImportReq, SyncLocalIcloudReq, BulkDeleteReq, BulkResetReq

router = APIRouter()


@router.post("/api/import")
def api_import(req: ImportReq):
    try:
        result = db.import_accounts(req.text, kind=req.kind)
    except ImportValidationError as e:
        return JSONResponse(
            status_code=422,
            content={"ok": False, "message": str(e), "errors": e.errors},
        )
    except MailProviderError as e:
        raise HTTPException(400, str(e))
    return {"ok": True, **result, "stats": db.stats()}


@router.post("/api/import/icloud_local")
def api_import_icloud_local(req: SyncLocalIcloudReq):
    """一键从本地 icloud 服务 (4173) 同步 unused 隐藏邮箱到号池。"""
    try:
        res = sync_icloud_to_muse(limit=req.limit)
    except FileNotFoundError as e:
        raise HTTPException(404, str(e))
    except Exception as e:
        raise HTTPException(500, f"同步本地 iCloud 邮箱失败: {e}")
    return {"ok": True, **res, "stats": db.stats()}


@router.get("/api/accounts")
def api_accounts(
    status: str = "", limit: int = Query(50, ge=1, le=1000),
    offset: int = Query(0, ge=0), kind: str = "",
):
    items = db.list_accounts(status=status, limit=limit, offset=offset, kind=kind)
    total = db.count_accounts(status=status, kind=kind)
    return {
        "ok": True,
        "items": items,
        "total": total,
        "by_kind": db.stats_by_kind(),
    }


@router.delete("/api/accounts/{email}")
def api_delete_account(email: str):
    if not db.delete_account(email):
        raise HTTPException(404, "not found")
    return {"ok": True}


@router.post("/api/accounts/bulk_delete")
def api_bulk_delete(req: BulkDeleteReq):
    if req.status:
        n = db.delete_accounts_by_status(req.status)
        return {"ok": True, "deleted": n, "by": "status", "stats": db.stats()}
    if req.emails:
        n = db.delete_accounts_by_emails(req.emails)
        return {"ok": True, "deleted": n, "by": "emails", "stats": db.stats()}
    raise HTTPException(400, "需要 status 或 emails")


@router.post("/api/accounts/reset_failed")
def api_reset_failed():
    n = db.reset_failed_to_available()
    return {"ok": True, "reset": n, "stats": db.stats()}


@router.post("/api/accounts/reset/{email}")
def api_reset_account(email: str):
    if not db.reset_to_available(email):
        raise HTTPException(404, f"邮箱 {email} 不存在")
    return {"ok": True, "email": email}


@router.post("/api/accounts/bulk_reset")
def api_bulk_reset(req: BulkResetReq):
    if not req.emails:
        raise HTTPException(400, "emails 不能为空")
    n = db.bulk_reset_to_available(req.emails)
    return {"ok": True, "reset": n, "stats": db.stats()}


@router.post("/api/accounts/release_stale")
def api_release_stale(stale_seconds: int = 1800):
    n = db.release_stale_in_use(stale_seconds=stale_seconds)
    return {"ok": True, "released": n, "stats": db.stats()}
