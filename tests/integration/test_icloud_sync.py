"""本地 iCloud 同步只领取未分配密钥的邮箱，验证并发和事务回滚。"""
import hashlib
import sqlite3
import sys
import threading
from concurrent.futures import ThreadPoolExecutor

import pytest


@pytest.fixture
def icloud_workbench(tmp_path, monkeypatch):
    from backend.integrations import icloud as import_icloud

    path = tmp_path / "workbench.db"
    with sqlite3.connect(path) as connection:
        connection.executescript("""
            CREATE TABLE hidden_addresses (
                id INTEGER PRIMARY KEY, email TEXT, local_state TEXT, created_at TEXT
            );
            CREATE TABLE address_public_access (
                address_id INTEGER PRIMARY KEY, token_hash TEXT,
                created_at TEXT, rotated_at TEXT
            );
        """)
        connection.executemany(
            "INSERT INTO hidden_addresses VALUES (?, ?, 'unused', ?)",
            [(i, f"user{i}@icloud.com", f"2026-01-01T00:00:{i:02d}Z") for i in range(12)],
        )
    monkeypatch.setattr(import_icloud, "ICLOUD_DB", path)
    monkeypatch.setattr(import_icloud, "TXT_OUTPUT", tmp_path / "icloud_accounts.txt")
    return import_icloud


def test_concurrent_sync_never_rotates_another_claims_key(icloud_workbench):
    service = icloud_workbench
    barrier = threading.Barrier(4)

    def claim():
        barrier.wait(timeout=5)
        return service.generate_icloud_lines(limit=3)

    with ThreadPoolExecutor(max_workers=4) as executor:
        results = list(executor.map(lambda _: claim(), range(4)))
    lines = [line for group in results for line in group]
    assert len(lines) == 12
    assert len({line.split("----", 1)[0] for line in lines}) == 12
    with sqlite3.connect(service.ICLOUD_DB) as connection:
        for line in lines:
            email, url = line.split("----", 1)
            token = url.rsplit("/", 2)[1]
            saved_hash = connection.execute(
                "SELECT p.token_hash FROM address_public_access p "
                "JOIN hidden_addresses h ON p.address_id=h.id WHERE h.email=?",
                (email,),
            ).fetchone()[0]
            assert saved_hash == hashlib.sha256(token.encode()).hexdigest()


def test_existing_public_access_key_is_preserved(icloud_workbench):
    service = icloud_workbench
    with sqlite3.connect(service.ICLOUD_DB) as connection:
        connection.execute(
            "INSERT INTO address_public_access(address_id, token_hash) VALUES (0, 'existing-hash')"
        )
    lines = service.generate_icloud_lines()
    assert len(lines) == 11
    assert all(not line.startswith("user0@") for line in lines)
    with sqlite3.connect(service.ICLOUD_DB) as connection:
        assert connection.execute(
            "SELECT token_hash FROM address_public_access WHERE address_id=0"
        ).fetchone()[0] == "existing-hash"


def test_failed_key_generation_rolls_back_entire_claim(icloud_workbench, monkeypatch):
    service = icloud_workbench
    calls = 0

    def fail_second_key(size):
        nonlocal calls
        calls += 1
        if calls == 2:
            raise RuntimeError("simulated key failure")
        return "offline-test-key"

    with monkeypatch.context() as context:
        context.setattr(service.secrets, "token_urlsafe", fail_second_key)
        with pytest.raises(RuntimeError, match="simulated key failure"):
            service.generate_icloud_lines(limit=2)
    with sqlite3.connect(service.ICLOUD_DB) as connection:
        assert connection.execute("SELECT COUNT(*) FROM address_public_access").fetchone()[0] == 0
    assert len(service.generate_icloud_lines(limit=2)) == 2


def test_sync_rejects_negative_limit(icloud_workbench):
    with pytest.raises(ValueError, match="limit"):
        icloud_workbench.generate_icloud_lines(limit=-1)


def test_repeated_sync_preserves_previously_exported_keys(icloud_workbench, monkeypatch):
    service = icloud_workbench
    monkeypatch.setattr(sys, "argv", ["scripts/import_icloud.py", "--limit", "2", "--save-only"])
    service.main()
    first = service.TXT_OUTPUT.read_text().splitlines()
    assert len(first) == 2
    result = service.sync_icloud_to_muse(limit=2)
    combined = service.TXT_OUTPUT.read_text().splitlines()
    assert result["found"] == 2
    assert combined[:2] == first
    assert len(combined) == 4
    assert len({line.split("----", 1)[0] for line in combined}) == 4


@pytest.mark.parametrize("failure", ["export", "import"])
def test_sync_recovers_committed_keys_after_downstream_failure(icloud_workbench, monkeypatch, tmp_path, failure):
    from backend.webui import db
    service = icloud_workbench
    db.close_connections()
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "muse.db")
    db.init_db()
    try:
        with monkeypatch.context() as context:
            target, name = (service, "_append_export") if failure == "export" else (db, "import_accounts")
            context.setattr(target, name, lambda *args, **kwargs: (_ for _ in ()).throw(OSError("injected downstream failure")))
            with pytest.raises(OSError, match="injected downstream failure"):
                service.sync_icloud_to_muse(limit=2)
        with sqlite3.connect(service.ICLOUD_DB) as connection:
            before = connection.execute("SELECT address_id,token_hash FROM address_public_access ORDER BY address_id").fetchall()
        result = service.sync_icloud_to_muse(limit=2)
        assert result["found"] == result["inserted"] == 2
        with sqlite3.connect(service.ICLOUD_DB) as connection:
            assert connection.execute("SELECT address_id,token_hash FROM address_public_access ORDER BY address_id").fetchall() == before
        assert len(service.TXT_OUTPUT.read_text().splitlines()) == 2
        assert db.stats()["total"] == 2
    finally:
        db.close_connections()
