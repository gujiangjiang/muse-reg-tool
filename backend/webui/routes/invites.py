"""Domain HTTP endpoints with original paths and response contracts."""
from __future__ import annotations
from fastapi import APIRouter
from fastapi import HTTPException, Query
from backend.webui import db
from backend.webui.schemas import InviteImportReq, InviteBulkDeleteReq, InviteResetReq

router = APIRouter()


@router.get("/api/invites")
def api_list_invites(
    status: str = "", limit: int = Query(50, ge=1, le=1000),
    offset: int = Query(0, ge=0),
):
    return {
        "ok": True,
        "items": db.list_invite_codes(status=status, limit=limit, offset=offset),
        "total": db.count_invite_codes(status=status),
        "stats": db.invite_stats(),
    }


@router.get("/api/invites/stats")
def api_invite_stats():
    return {"ok": True, "stats": db.invite_stats()}


@router.post("/api/invites/import")
def api_import_invites(req: InviteImportReq):
    if not (req.text or "").strip():
        raise HTTPException(400, "请输入邀请码")
    res = db.import_invite_codes(req.text, max_uses=req.max_uses, source="manual")
    return {"ok": True, **res, "stats": db.invite_stats()}


@router.post("/api/invites/bulk_delete")
def api_delete_invites(req: InviteBulkDeleteReq):
    n = db.delete_invite_codes(codes=req.codes, status=req.status)
    return {"ok": True, "deleted": n, "stats": db.invite_stats()}


@router.post("/api/invites/reset")
def api_reset_invites(req: InviteResetReq):
    n = db.reset_invite_codes(codes=req.codes)
    return {"ok": True, "reset": n, "stats": db.invite_stats()}
