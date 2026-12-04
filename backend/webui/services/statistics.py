"""Statistics response shared by health and stats endpoints."""
from backend.webui import db


def statistics_snapshot():
    return {"ok": True, "stats": db.stats(), "invites": db.invite_stats(), "registered": db.registered_stats()}
