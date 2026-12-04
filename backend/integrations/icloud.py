#!/usr/bin/env python3
"""一键将本地 iCloud 服务 (../icloud) 下生成的 iCloud 隐藏邮箱导入 muse-reg 号池。

功能：
1. 读取 ../icloud/data/workbench.db 中的 unused 邮箱（支持通过环境变量 ICLOUD_DB_PATH 覆盖）
2. 为邮箱生成公开访问 token（写入 address_public_access）
3. 拼装为 muse-reg 支持的 2 段格式：email----http://127.0.0.1:4173/openapi/mail/<email>/<token>/latest
4. 追加导出到 var/exports/icloud_accounts.txt 并一键写入本地号池数据库
"""

import hashlib
import os
import secrets
import sqlite3
import threading
import urllib.parse
from pathlib import Path

from backend.paths import PROJECT_ROOT, icloud_export_path
from .icloud_transfer import acknowledge, journal_path, pending_lines, remember

_sync_lock = threading.RLock()

ICLOUD_DB = Path(
    os.environ.get("ICLOUD_DB_PATH")
    or PROJECT_ROOT.parent / "icloud" / "data" / "workbench.db"
)
TXT_OUTPUT = icloud_export_path()


def generate_icloud_lines(limit: int = 0) -> list[str]:
    if limit < 0:
        raise ValueError("limit 不能为负数")
    if not ICLOUD_DB.exists():
        raise FileNotFoundError(f"未找到本地 iCloud 数据库: {ICLOUD_DB}")

    con = sqlite3.connect(str(ICLOUD_DB), timeout=15)
    lines = []
    try:
        with con:
            # 在读取候选邮箱前取得写锁，避免并发同步读到同一批未分配密钥的邮箱。
            con.execute("BEGIN IMMEDIATE")
            query = """
            SELECT h.id, h.email
            FROM hidden_addresses h
            LEFT JOIN address_public_access p ON p.address_id = h.id
            WHERE h.local_state = 'unused' AND p.token_hash IS NULL
            ORDER BY h.created_at ASC, h.id ASC
            """
            params = ()
            if limit > 0:
                query += " LIMIT ?"
                params = (limit,)

            for addr_id, email in con.execute(query, params).fetchall():
                token = secrets.token_urlsafe(32)
                new_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
                encoded_email = urllib.parse.quote(email)
                relay_url = f"http://127.0.0.1:4173/openapi/mail/{encoded_email}/{token}/latest"
                line = f"{email}----{relay_url}"
                remember(journal_path(TXT_OUTPUT), ICLOUD_DB, addr_id, new_hash, line)
                cur = con.execute(
                    """
                    INSERT INTO address_public_access (address_id, token_hash, created_at)
                    VALUES (?, ?, datetime('now'))
                    ON CONFLICT(address_id) DO UPDATE SET
                        token_hash = excluded.token_hash,
                        rotated_at = excluded.created_at
                    WHERE address_public_access.token_hash IS NULL
                    """,
                    (addr_id, new_hash),
                )
                if cur.rowcount != 1:
                    continue
                lines.append(line)
    finally:
        con.close()
    return lines


def _append_export(lines: list[str]) -> None:
    """追加本轮生成的取件密钥，保留先前同步或 save-only 的导出。"""
    if not lines:
        return
    TXT_OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    existing = set(TXT_OUTPUT.read_text(encoding="utf-8").splitlines()) if TXT_OUTPUT.exists() else set()
    lines = [line for line in lines if line not in existing]
    if not lines:
        return
    descriptor = os.open(TXT_OUTPUT, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    with os.fdopen(descriptor, "a", encoding="utf-8") as output:
        output.write("\n".join(lines) + "\n")
        output.flush()
        os.fsync(output.fileno())


def _transfer_lines(limit):
    if limit < 0:
        raise ValueError("limit 不能为负数")
    if not ICLOUD_DB.exists():
        raise FileNotFoundError(f"未找到本地 iCloud 数据库: {ICLOUD_DB}")
    pending = pending_lines(journal_path(TXT_OUTPUT), ICLOUD_DB, limit)
    if limit and len(pending) >= limit:
        return pending
    return pending + generate_icloud_lines(limit=limit - len(pending) if limit else 0)


def sync_icloud_to_muse(limit: int = 0, save_txt: bool = True) -> dict:
    """供 WebUI 或脚本调用：同步本地 4173 unused 邮箱进入 muse-reg 号池。"""
    with _sync_lock:
        lines = _transfer_lines(limit)
        if not lines:
            return {"found": 0, "parsed": 0, "inserted": 0, "updated": 0, "skipped": 0}
        if save_txt:
            _append_export(lines)
        from backend.webui import db

        res = db.import_accounts("\n".join(lines), kind="icloud_relay")
        acknowledge(journal_path(TXT_OUTPUT), ICLOUD_DB, lines)
        return {"found": len(lines), **res}


def main():
    import argparse

    parser = argparse.ArgumentParser(description="导入本地 iCloud 邮箱到 muse-reg")
    parser.add_argument("--limit", type=int, default=0, help="限制导入数量（默认全部）")
    parser.add_argument("--save-only", action="store_true", help="只保存到 txt，不写入 webui.db")
    args = parser.parse_args()
    if args.limit < 0:
        parser.error("--limit 不能为负数")

    with _sync_lock:
        lines = _transfer_lines(args.limit)
        if not lines:
            print("[!] 没有可用的 unused 邮箱")
            return
        _append_export(lines)
        print(f"[+] 已导出 {len(lines)} 个账号到: {TXT_OUTPUT}")
        if not args.save_only:
            from backend.webui import db
            res = db.import_accounts("\n".join(lines), kind="icloud_relay")
            print(f"[+] 成功同步到 muse-reg 号池: {res}")
        acknowledge(journal_path(TXT_OUTPUT), ICLOUD_DB, lines)


if __name__ == "__main__":
    main()
