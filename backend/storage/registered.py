"""SQLite registered responsibilities; public compatibility remains in webui.db."""
import json
import time
from typing import Optional
from .connection import _conn, _lock, _transaction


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
