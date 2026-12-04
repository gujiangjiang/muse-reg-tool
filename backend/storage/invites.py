"""SQLite invites responsibilities; public compatibility remains in webui.db."""
import re
import time
from typing import Optional
from .connection import _conn, _lock, _transaction, _invite_inflight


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
