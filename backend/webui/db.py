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


_DIRECT_REG_COLS = {
    "email", "password", "account_id", "access_token", "session_token",
    "refresh_token", "id_token", "device_id", "csrf_token", "cookie_header",
    "totp_secret", "totp_factor_id", "status", "stage", "own_code",
    "used_invite_code", "ip",
}


def save_registered(d: dict) -> None:
    """保存或合并更新 Muse 注册结果（保留已有非空凭证与自有邀请码）。"""
    email = (d.get("email") or "").strip().lower()
    if not email:
        return

    extra_in = {k: v for k, v in d.items() if k not in _DIRECT_REG_COLS}
    with _lock, _transaction():
        con = _conn()
        prev = con.execute("SELECT * FROM registered WHERE email=?", (email,)).fetchone()
        prev_dict = dict(prev) if prev else {}
        prev_extra = {}
        if prev_dict.get("extra_json"):
            try:
                prev_extra = json.loads(prev_dict["extra_json"])
            except Exception:
                prev_extra = {}

        merged_extra = {**prev_extra, **extra_in}

        def pick(key: str) -> str:
            val = str(d.get(key) or "").strip()
            if val:
                return val
            return str(prev_dict.get(key) or "").strip()

        session_token = pick("session_token")
        cookie_header = pick("cookie_header") or (f"hatch_sess={session_token}" if session_token else "")
        status = str(d.get("status") or "").strip() or str(prev_dict.get("status") or "activated")
        if prev_dict.get("status") == "redeemed" and status != "redeemed":
            status = "redeemed"

        con.execute(
            "INSERT OR REPLACE INTO registered "
            "(email, password, account_id, access_token, session_token, refresh_token, "
            "id_token, device_id, csrf_token, cookie_header, totp_secret, totp_factor_id, "
            "status, stage, own_code, used_invite_code, ip, extra_json, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                email,
                pick("password"),
                pick("account_id"),
                pick("access_token"),
                session_token,
                pick("refresh_token"),
                pick("id_token"),
                pick("device_id"),
                pick("csrf_token"),
                cookie_header,
                pick("totp_secret"),
                pick("totp_factor_id"),
                status,
                pick("stage"),
                pick("own_code"),
                pick("used_invite_code"),
                pick("ip"),
                json.dumps(merged_extra, ensure_ascii=False) if merged_extra else None,
                prev_dict.get("created_at") or time.time(),
            ),
        )


def update_live_check(email: str, live_info: dict, own_code: str = "") -> None:
    email = (email or "").strip().lower()
    if not email:
        return
    with _lock, _transaction():
        con = _conn()
        row = con.execute("SELECT extra_json, own_code FROM registered WHERE email=?", (email,)).fetchone()
        if not row:
            return
        extra = {}
        if row["extra_json"]:
            try:
                extra = json.loads(row["extra_json"])
            except Exception:
                extra = {}
        extra["live_check"] = live_info
        final_own = (own_code or "").strip() or (row["own_code"] or "").strip()
        con.execute(
            "UPDATE registered SET extra_json=?, own_code=? WHERE email=?",
            (json.dumps(extra, ensure_ascii=False), final_own, email),
        )


def update_redemption(
    email: str,
    *,
    status: str,
    used_code: str = "",
    own_code: str = "",
    session_token: str = "",
    vm_id: str = "",
) -> None:
    email = (email or "").strip().lower()
    if not email:
        return
    with _lock, _transaction():
        con = _conn()
        row = con.execute("SELECT * FROM registered WHERE email=?", (email,)).fetchone()
        if not row:
            return
        final_sess = (session_token or "").strip() or (row["session_token"] or "")
        final_cookie = f"hatch_sess={final_sess}" if final_sess else (row["cookie_header"] or "")
        final_own = (own_code or "").strip() or (row["own_code"] or "")
        final_used = (used_code or "").strip() or (row["used_invite_code"] or "")
        final_vm = (vm_id or "").strip() or (row["device_id"] or "")
        con.execute(
            "UPDATE registered SET status=?, stage='own_code', used_invite_code=?, "
            "own_code=?, session_token=?, cookie_header=?, device_id=? WHERE email=?",
            (status, final_used, final_own, final_sess, final_cookie, final_vm, email),
        )


def _registered_where(filt: str) -> str:
    if filt == "redeemed":
        return "WHERE status = 'redeemed'"
    if filt == "has_own_code":
        return "WHERE length(coalesce(own_code, '')) > 0"
    if filt == "activated":
        return "WHERE status IN ('activated', 'registered_pending_redemption')"
    if filt == "waitlist":
        return "WHERE status = 'registered_waitlist'"
    if filt == "unchecked":
        return "WHERE (extra_json IS NULL OR extra_json NOT LIKE '%\"live_check\"%')"
    if filt == "live":
        return "WHERE extra_json LIKE '%\"status\": \"live\"%' OR extra_json LIKE '%\"status\":\"live\"%'"
    if filt == "token_invalid":
        return (
            "WHERE extra_json LIKE '%\"token_invalid\"%' "
            "OR extra_json LIKE '%\"forbidden\"%'"
        )
    return ""


def count_registered(filter_rt: str = "all") -> int:
    con = _conn()
    cur = con.execute(f"SELECT COUNT(*) FROM registered {_registered_where(filter_rt)}")
    return cur.fetchone()[0]


def registered_stats() -> dict:
    con = _conn()
    total = con.execute("SELECT COUNT(*) FROM registered").fetchone()[0]
    redeemed = con.execute("SELECT COUNT(*) FROM registered WHERE status='redeemed'").fetchone()[0]
    activated = con.execute(
        "SELECT COUNT(*) FROM registered WHERE status IN ('activated', 'registered_pending_redemption')"
    ).fetchone()[0]
    waitlist = con.execute(
        "SELECT COUNT(*) FROM registered WHERE status='registered_waitlist'"
    ).fetchone()[0]
    own_codes = con.execute(
        "SELECT COUNT(*) FROM registered WHERE length(coalesce(own_code, '')) > 0"
    ).fetchone()[0]
    return {
        "total": total,
        "redeemed": redeemed,
        "activated": activated,
        "waitlist": waitlist,
        "own_codes": own_codes,
    }


def list_registered(limit: int = 20, offset: int = 0, filter_rt: str = "all") -> list[dict]:
    con = _conn()
    where = _registered_where(filter_rt)
    cur = con.execute(
        f"SELECT email, account_id, status, stage, own_code, used_invite_code, ip, "
        f"device_id, length(access_token) AS at_len, length(session_token) AS st_len, "
        f"extra_json, created_at FROM registered "
        f"{where} ORDER BY created_at DESC LIMIT ? OFFSET ?",
        (limit, offset),
    )
    rows = []
    for r in cur.fetchall():
        d = dict(r)
        live_check = None
        persona = ""
        if d.get("extra_json"):
            try:
                extra = json.loads(d["extra_json"])
                live_check = extra.get("live_check")
                ln = extra.get("last_name") or ""
                fn = extra.get("first_name") or ""
                if ln or fn:
                    persona = f"{ln} {fn}".strip()
            except Exception:
                pass
        d["live_check"] = live_check
        d["persona"] = persona
        d.pop("extra_json", None)
        rows.append(d)
    return rows


def list_registered_full(limit: int = 5000) -> list[dict]:
    con = _conn()
    cur = con.execute(
        "SELECT r.*, a.relay_url AS relay_url "
        "FROM registered r LEFT JOIN outlook_accounts a ON a.email = r.email "
        "ORDER BY r.created_at DESC LIMIT ?",
        (limit,),
    )
    out = []
    for row in cur.fetchall():
        d = dict(row)
        if d.get("extra_json"):
            try:
                d["extra"] = json.loads(d["extra_json"])
            except Exception:
                d["extra"] = {}
        else:
            d["extra"] = {}
        d.pop("extra_json", None)
        out.append(d)
    return out


def list_registered_by_emails(emails: list[str]) -> list[dict]:
    cleaned = [e.strip().lower() for e in (emails or []) if e and e.strip()]
    if not cleaned:
        return []

    con = _conn()
    out = []
    CHUNK = 500
    for i in range(0, len(cleaned), CHUNK):
        part = cleaned[i:i + CHUNK]
        placeholders = ",".join("?" * len(part))
        cur = con.execute(
            f"SELECT r.*, a.relay_url AS relay_url "
            f"FROM registered r LEFT JOIN outlook_accounts a ON a.email = r.email "
            f"WHERE r.email IN ({placeholders})",
            part,
        )
        for row in cur.fetchall():
            d = dict(row)
            if d.get("extra_json"):
                try:
                    d["extra"] = json.loads(d["extra_json"])
                except Exception:
                    d["extra"] = {}
            else:
                d["extra"] = {}
            d.pop("extra_json", None)
            out.append(d)

    out.sort(key=lambda d: d.get("created_at") or 0, reverse=True)
    return out


def get_registered(email: str) -> Optional[dict]:
    con = _conn()
    cur = con.execute(
        "SELECT r.*, a.relay_url AS relay_url "
        "FROM registered r LEFT JOIN outlook_accounts a ON a.email = r.email "
        "WHERE r.email=?",
        (email.lower(),),
    )
    row = cur.fetchone()
    if not row:
        return None
    out = dict(row)
    if out.get("extra_json"):
        try:
            out["extra"] = json.loads(out["extra_json"])
        except Exception:
            out["extra"] = {}
    else:
        out["extra"] = {}
    out.pop("extra_json", None)
    return out


def delete_registered(email: str) -> bool:
    with _lock, _transaction():
        con = _conn()
        rc = con.execute("DELETE FROM registered WHERE email=?", (email.lower(),))
        return rc.rowcount > 0


def delete_registered_by_emails(emails: list[str]) -> int:
    cleaned = [e.strip().lower() for e in (emails or []) if e and e.strip()]
    if not cleaned:
        return 0
    with _lock, _transaction():
        con = _conn()
        placeholders = ",".join("?" * len(cleaned))
        rc = con.execute(
            f"DELETE FROM registered WHERE email IN ({placeholders})",
            cleaned,
        )
        return rc.rowcount


def delete_all_registered() -> int:
    with _lock, _transaction():
        con = _conn()
        rc = con.execute("DELETE FROM registered")
        return rc.rowcount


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
