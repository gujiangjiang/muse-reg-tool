"""Shared paths for source assets and runtime state."""
from __future__ import annotations

import os
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
RUNTIME_DIR = PROJECT_ROOT / "var"
FRONTEND_DIST = PROJECT_ROOT / "frontend" / "dist"


def runtime_path(environment_key: str, relative_path: str, legacy_path: str | None = None) -> Path:
    """Resolve an explicit runtime override or the organized default path.

    Existing data in the former ``webui/`` runtime directory is kept in place
    until the user moves it, rather than silently starting with a new database.
    """
    override = os.environ.get(environment_key)
    if override:
        return Path(override).expanduser()

    default = RUNTIME_DIR / relative_path
    if default.exists():
        return default

    if legacy_path:
        legacy = PROJECT_ROOT / legacy_path
        if legacy.exists():
            return legacy

    return default


def database_path() -> Path:
    return runtime_path("MUSE_DB_PATH", "webui.db", "webui/webui.db")


def log_directory() -> Path:
    return runtime_path("MUSE_LOG_DIR", "logs", "webui/logs")


def icloud_export_path() -> Path:
    legacy_export = PROJECT_ROOT / "icloud_accounts.txt"
    if legacy_export.exists():
        return legacy_export
    return RUNTIME_DIR / "exports" / "icloud_accounts.txt"
