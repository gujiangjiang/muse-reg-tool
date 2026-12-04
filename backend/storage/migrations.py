"""SQLite migrations responsibilities; public compatibility remains in webui.db."""
from .connection import _conn


def init_db():
    con = _conn()
    con.executescript("""
        CREATE TABLE IF NOT EXISTS outlook_accounts (
            email           TEXT PRIMARY KEY,
            password        TEXT,
            client_id       TEXT,
            refresh_token   TEXT,
            relay_url       TEXT,
            kind            TEXT NOT NULL DEFAULT 'icloud_relay',
            status          TEXT NOT NULL DEFAULT 'available',
            imported_at     REAL,
            claimed_at      REAL,
            finished_at     REAL,
            fail_reason     TEXT
        );

        CREATE INDEX IF NOT EXISTS idx_outlook_status ON outlook_accounts(status);

        CREATE TABLE IF NOT EXISTS settings (
            key     TEXT PRIMARY KEY,
            value   TEXT
        );

        CREATE TABLE IF NOT EXISTS registered (
            email               TEXT PRIMARY KEY,
            password            TEXT,
            account_id          TEXT,
            access_token        TEXT,
            session_token       TEXT,
            refresh_token       TEXT,
            id_token            TEXT,
            device_id           TEXT,
            csrf_token          TEXT,
            cookie_header       TEXT,
            totp_secret         TEXT,
            totp_factor_id      TEXT,
            status              TEXT,
            stage               TEXT,
            own_code            TEXT,
            used_invite_code    TEXT,
            ip                  TEXT,
            extra_json          TEXT,
            created_at          REAL
        );

        CREATE TABLE IF NOT EXISTS runs (
            run_id          TEXT PRIMARY KEY,
            email           TEXT,
            status          TEXT,
            stage           TEXT,
            started_at      REAL,
            finished_at     REAL,
            log_path        TEXT,
            error           TEXT,
            error_category  TEXT
        );

        CREATE TABLE IF NOT EXISTS invite_codes (
            code        TEXT PRIMARY KEY,
            status      TEXT NOT NULL DEFAULT 'available',
            used_count  INTEGER NOT NULL DEFAULT 0,
            max_uses    INTEGER NOT NULL DEFAULT 30,
            source      TEXT DEFAULT 'manual',
            note        TEXT,
            created_at  REAL,
            updated_at  REAL
        );

        CREATE INDEX IF NOT EXISTS idx_invite_status ON invite_codes(status);
    """)
    con.commit()

    # 增量列迁移（兼容存量空库或旧库）
    run_cols = {r[1] for r in con.execute("PRAGMA table_info(runs)").fetchall()}
    for col in ("error_category", "stage"):
        if col not in run_cols:
            con.execute(f"ALTER TABLE runs ADD COLUMN {col} TEXT")
            con.commit()

    acc_cols = {r[1] for r in con.execute("PRAGMA table_info(outlook_accounts)").fetchall()}
    if "kind" not in acc_cols:
        con.execute("ALTER TABLE outlook_accounts ADD COLUMN kind TEXT NOT NULL DEFAULT 'icloud_relay'")
        con.commit()
    if "relay_url" not in acc_cols:
        con.execute("ALTER TABLE outlook_accounts ADD COLUMN relay_url TEXT")
        con.commit()
    con.execute("CREATE INDEX IF NOT EXISTS idx_outlook_kind ON outlook_accounts(kind, status)")
    con.commit()

    reg_cols = {r[1] for r in con.execute("PRAGMA table_info(registered)").fetchall()}
    for col in (
        "totp_secret", "totp_factor_id", "account_id", "status",
        "stage", "own_code", "used_invite_code", "ip",
    ):
        if col not in reg_cols:
            con.execute(f"ALTER TABLE registered ADD COLUMN {col} TEXT")
            con.commit()
