from backend.webui.services.statistics import statistics_snapshot
"""Domain HTTP endpoints with original paths and response contracts."""
from fastapi import APIRouter
from backend.webui import db

router = APIRouter()


@router.get("/api/health")
def health():
    return statistics_snapshot()


@router.get("/api/stats")
def api_stats():
    return statistics_snapshot()
