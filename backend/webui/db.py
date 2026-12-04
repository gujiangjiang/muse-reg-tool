"""SQLite 数据存储层（邮箱号池 + 邀请码池 + Muse 注册结果 + 运行记录 + 全局配置）。"""
from __future__ import annotations

import json
import re
import sqlite3
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Optional

from backend.paths import database_path

DB_PATH = database_path()

from backend.storage import connection as _connection
from backend.storage.connection import (
    _lock,
    _invite_inflight,
    _tls,
    _all_conns,
    _conn_pool_lock,
    _transaction,
    _conn,
    close_thread_connections,
    close_connections,
)

_connection.configure_path(lambda: DB_PATH)
# 内存中记录每个邀请码当前并发占用数，支持 1 个码 (max_uses=30) 被多个并发 worker 同时安全领用

from backend.core.config import DEFAULT_MAIL_SOURCE


from backend.storage.migrations import (
    init_db,
)


# ════════════════════════ 邮箱号池 ════════════════════════


from backend.storage.accounts import (
    parse_lines,
    import_accounts,
    count_accounts,
    list_accounts,
    stats_by_kind,
    get_account,
    claim_account,
    claim_next,
    mark_done,
    mark_failed,
    release_unused,
    reset_to_available,
    bulk_reset_to_available,
    reset_failed_to_available,
    release_stale_in_use,
    delete_account,
    delete_accounts_by_status,
    delete_accounts_by_emails,
    stats,
)


# ════════════════════════ 邀请码池 (invite_codes) ════════════════════════


from backend.storage.invites import (
    _clean_code,
    import_invite_codes,
    claim_invite_code,
    finish_invite_code,
    list_invite_codes,
    count_invite_codes,
    invite_stats,
    delete_invite_codes,
    reset_invite_codes,
)


# ════════════════════════ 注册结果 (registered) ════════════════════════


from backend.storage.registered import (
    _DIRECT_REG_COLS,
    save_registered,
    update_live_check,
    update_redemption,
    _registered_where,
    count_registered,
    registered_stats,
    list_registered,
    list_registered_full,
    list_registered_by_emails,
    get_registered,
    delete_registered,
    delete_registered_by_emails,
    delete_all_registered,
)


# ════════════════════════ 运行记录 (runs) ════════════════════════


def create_run(run_id: str, email: str, log_path: str) -> None:
    with _lock, _transaction():
        con = _conn()
        con.execute(
            "INSERT INTO runs(run_id, email, status, stage, started_at, log_path) "
            "VALUES (?, ?, 'running', 'initialized', ?, ?)",
            (run_id, email.lower(), time.time(), log_path),
        )


def finish_run(
    run_id: str,
    status: str,
    error: str = "",
    category: str = "",
    stage: str = "",
    email: str = "",
) -> None:
    with _lock, _transaction():
        con = _conn()
        if email:
            con.execute(
                "UPDATE runs SET email=?, status=?, stage=?, finished_at=?, error=?, error_category=? WHERE run_id=?",
                (email.lower(), status, stage or None, time.time(), (error or "")[:500], category or None, run_id),
            )
        else:
            con.execute(
                "UPDATE runs SET status=?, stage=?, finished_at=?, error=?, error_category=? WHERE run_id=?",
                (status, stage or None, time.time(), (error or "")[:500], category or None, run_id),
            )


def get_run(run_id: str) -> Optional[dict]:
    con = _conn()
    row = con.execute("SELECT * FROM runs WHERE run_id=?", (run_id,)).fetchone()
    return dict(row) if row else None


def list_runs(limit: int = 50) -> list[dict]:
    con = _conn()
    cur = con.execute("SELECT * FROM runs ORDER BY started_at DESC LIMIT ?", (limit,))
    return [dict(r) for r in cur.fetchall()]


# ════════════════════════ 配置 (settings) ════════════════════════


def get_setting(key: str, default: str = "") -> str:
    con = _conn()
    cur = con.execute("SELECT value FROM settings WHERE key=?", (key,))
    row = cur.fetchone()
    return row["value"] if row else default


def set_setting(key: str, value) -> None:
    with _lock, _transaction():
        con = _conn()
        con.execute(
            "INSERT INTO settings(key, value) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, str(value)),
        )


def get_mail_config() -> dict:
    from backend.mail.providers import list_providers

    out = {"mail_source": get_setting("mail_source", DEFAULT_MAIL_SOURCE)}
    for p in list_providers():
        for f in p["config_fields"]:
            key = f["key"]
            if f.get("type") == "password":
                out[key] = "***" if get_setting(key) else ""
            else:
                out[key] = get_setting(key, "")
    return out


def save_mail_config(data: dict) -> None:
    from backend.mail.providers import get_provider_class, list_providers

    if "mail_source" in data:
        src = str(data["mail_source"]).strip().lower()
        get_provider_class(src)
        set_setting("mail_source", src)

    for p in list_providers():
        for f in p["config_fields"]:
            key = f["key"]
            if key not in data:
                continue
            val = data[key]
            if f.get("type") == "password":
                if not val or val == "***":
                    continue
            set_setting(key, str(val).strip())


def get_mail_settings() -> dict:
    from backend.mail.providers import list_providers

    out = {"mail_source": get_setting("mail_source", DEFAULT_MAIL_SOURCE)}
    for p in list_providers():
        for f in p["config_fields"]:
            out[f["key"]] = get_setting(f["key"], "")
    return out


init_db()


def __getattr__(name):
    if name == "_conn_generation":
        return _connection._conn_generation
    raise AttributeError(name)
