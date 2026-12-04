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


def _clean_code(raw: str) -> str:
    s = (raw or "").strip()
    if not s or s.startswith("#"):
        return ""
    # 允许带 URL 粘贴，如 https://muse.ai/?invite=XXXX 或纯邀请码
    m = re.search(r"[?&](?:invite|code)=([A-Za-z0-9_-]{4,64})", s, re.I)
    if m:
        return m.group(1)
    return s


def import_invite_codes(text_or_list, max_uses: int = 30, source: str = "manual") -> dict:
    if isinstance(text_or_list, str):
        lines = text_or_list.splitlines()
    else:
        lines = list(text_or_list or [])

    codes = []
    seen = set()
    for ln in lines:
        c = _clean_code(str(ln))
        if c and c not in seen:
            seen.add(c)
            codes.append(c)

    max_uses = max(1, int(max_uses or 30))
    now = time.time()
    inserted = skipped = 0
    with _lock, _transaction():
        con = _conn()
        for c in codes:
            row = con.execute("SELECT code FROM invite_codes WHERE code=?", (c,)).fetchone()
            if row is None:
                con.execute(
                    "INSERT INTO invite_codes(code, status, used_count, max_uses, source, created_at, updated_at) "
                    "VALUES (?, 'available', 0, ?, ?, ?, ?)",
                    (c, max_uses, source, now, now),
                )
                inserted += 1
            else:
                skipped += 1
    return {"parsed": len(codes), "inserted": inserted, "skipped": skipped}


def claim_invite_code() -> Optional[str]:
    """按先进先出领取一个还有余量的邀请码（支持同一码并发多次兑换直到 max_uses）。"""
    with _lock:
        con = _conn()
        rows = con.execute(
            "SELECT code, used_count, max_uses FROM invite_codes "
            "WHERE status='available' AND used_count < max_uses "
            "ORDER BY created_at ASC"
        ).fetchall()
        for r in rows:
            code = r["code"]
            inflight = _invite_inflight.get(code, 0)
            if r["used_count"] + inflight < r["max_uses"]:
                _invite_inflight[code] = inflight + 1
                return code
        return None


def finish_invite_code(code: str, ok: bool, reason: str = "") -> None:
    """回写邀请码兑换结果。"""
    code = (code or "").strip()
    if not code:
        return
    now = time.time()
    with _lock, _transaction():
        if code in _invite_inflight:
            _invite_inflight[code] = max(0, _invite_inflight[code] - 1)
            if _invite_inflight[code] == 0:
                _invite_inflight.pop(code, None)

        con = _conn()
        row = con.execute(
            "SELECT used_count, max_uses, status FROM invite_codes WHERE code=?", (code,)
        ).fetchone()
        if not row:
            return
        if ok:
            new_used = int(row["used_count"] or 0) + 1
            new_status = "exhausted" if new_used >= int(row["max_uses"] or 30) else "available"
            con.execute(
                "UPDATE invite_codes SET used_count=?, status=?, updated_at=?, note=? WHERE code=?",
                (new_used, new_status, now, "redeemed", code),
            )
        elif reason == "used_up":
            con.execute(
                "UPDATE invite_codes SET status='exhausted', used_count=max_uses, updated_at=?, note=? WHERE code=?",
                (now, "服务端返回 used_up (已达30次上限)", code),
            )
        elif reason == "invalid":
            con.execute(
                "UPDATE invite_codes SET status='invalid', updated_at=?, note=? WHERE code=?",
                (now, "服务端返回 invalid (邀请码无效)", code),
            )


def list_invite_codes(status: str = "", limit: int = 100, offset: int = 0) -> list[dict]:
    con = _conn()
    sql = "SELECT * FROM invite_codes"
    args: list = []
    if status:
        sql += " WHERE status=?"
        args.append(status.strip().lower())
    sql += " ORDER BY created_at DESC LIMIT ? OFFSET ?"
    args += [limit, offset]
    rows = [dict(r) for r in con.execute(sql, args).fetchall()]
    with _lock:
        for r in rows:
            r["in_flight"] = _invite_inflight.get(r["code"], 0)
    return rows


def count_invite_codes(status: str = "") -> int:
    con = _conn()
    if status:
        return con.execute(
            "SELECT COUNT(*) FROM invite_codes WHERE status=?", (status.strip().lower(),)
        ).fetchone()[0]
    return con.execute("SELECT COUNT(*) FROM invite_codes").fetchone()[0]


def invite_stats() -> dict:
    con = _conn()
    cur = con.execute(
        "SELECT status, COUNT(*) AS n, "
        "SUM(CASE WHEN status='available' AND max_uses > used_count THEN (max_uses - used_count) ELSE 0 END) AS rem "
        "FROM invite_codes GROUP BY status"
    )
    out = {"available": 0, "exhausted": 0, "invalid": 0, "total": 0, "remaining_uses": 0}
    for r in cur.fetchall():
        st = r["status"]
        if st in out:
            out[st] = r["n"]
        out["total"] += r["n"]
        out["remaining_uses"] += int(r["rem"] or 0)
    return out


def delete_invite_codes(codes: Optional[list[str]] = None, status: str = "") -> int:
    with _lock, _transaction():
        con = _conn()
        if status == "all":
            _invite_inflight.clear()
            rc = con.execute("DELETE FROM invite_codes")
            return rc.rowcount
        if status:
            rc = con.execute("DELETE FROM invite_codes WHERE status=?", (status.strip().lower(),))
            return rc.rowcount
        cleaned = [c.strip() for c in (codes or []) if c and c.strip()]
        if not cleaned:
            return 0
        for c in cleaned:
            _invite_inflight.pop(c, None)
        placeholders = ",".join("?" * len(cleaned))
        rc = con.execute(f"DELETE FROM invite_codes WHERE code IN ({placeholders})", cleaned)
        return rc.rowcount


def reset_invite_codes(codes: Optional[list[str]] = None) -> int:
    now = time.time()
    with _lock, _transaction():
        con = _conn()
        if codes:
            cleaned = [c.strip() for c in codes if c and c.strip()]
            if not cleaned:
                return 0
            placeholders = ",".join("?" * len(cleaned))
            rc = con.execute(
                f"UPDATE invite_codes SET status='available', used_count=0, note=NULL, updated_at=? "
                f"WHERE code IN ({placeholders})",
                [now, *cleaned],
            )
        else:
            rc = con.execute(
                "UPDATE invite_codes SET status='available', note=NULL, updated_at=? "
                "WHERE status IN ('exhausted', 'invalid') AND used_count < max_uses",
                (now,),
            )
        return rc.rowcount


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
