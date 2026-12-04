"""Domain HTTP endpoints with original paths and response contracts."""
from __future__ import annotations
from fastapi import APIRouter
from backend.webui import db

router = APIRouter()


@router.get("/api/health")
def health():
    return {
        "ok": True,
        "stats": db.stats(),
        "invites": db.invite_stats(),
        "registered": db.registered_stats(),
    }


@router.get("/api/stats")
def api_stats():
    return {
        "ok": True,
        "stats": db.stats(),
        "invites": db.invite_stats(),
        "registered": db.registered_stats(),
    }
