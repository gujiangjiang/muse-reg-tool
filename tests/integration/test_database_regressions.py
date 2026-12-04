"""SQLite 连接生命周期与号池凭据更新回归。"""
import threading
import sqlite3
from concurrent.futures import ThreadPoolExecutor

import pytest


@pytest.fixture
def temporary_database(tmp_path, monkeypatch):
    from backend.webui import db

    db.close_connections()
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "regressions.db")
    db.init_db()
    yield db
    db.close_connections()


def test_worker_reopens_connection_after_pool_cleanup(temporary_database):
    db = temporary_database
    ready = threading.Event()
    resume = threading.Event()

    def worker():
        assert db.stats()["total"] == 0
        ready.set()
        assert resume.wait(5)
        return db.stats()["total"]

    with ThreadPoolExecutor(max_workers=1) as executor:
        future = executor.submit(worker)
        try:
            assert ready.wait(5)
            db.close_connections()
        finally:
            resume.set()
        assert future.result(timeout=5) == 0


@pytest.mark.parametrize("changed_field", ["password", "client_id"])
@pytest.mark.parametrize("status", ["available", "failed", "in_use", "done"])
def test_reimport_updates_credentials_without_reusing_consumed_mailbox(
    temporary_database, changed_field, status
):
    db = temporary_database
    email = "user@example.test"
    credentials = {"password": "old-password", "client_id": "old-client"}
    refresh = "offline-refresh-token-value"

    def import_credentials():
        return db.import_accounts(
            f"{email}----{credentials['password']}----{credentials['client_id']}----{refresh}",
            kind="outlook",
        )

    assert import_credentials()["inserted"] == 1
    if status == "failed":
        db.mark_failed(email, "old credentials")
    elif status == "in_use":
        assert db.claim_account(email) is not None
    elif status == "done":
        db.mark_done(email)
    credentials[changed_field] = "new-value"
    assert import_credentials()["updated"] == 1
    row = db.get_account(email)
    assert row[changed_field] == "new-value"
    assert row["status"] == ("available" if status == "failed" else status)
    assert import_credentials()["skipped"] == 1


def test_failed_batch_cannot_be_committed_by_next_operation(temporary_database):
    db = temporary_database
    connection = db._conn()
    connection.execute("""
        CREATE TRIGGER reject_second BEFORE INSERT ON outlook_accounts
        WHEN NEW.email='second@example.test'
        BEGIN SELECT RAISE(ABORT, 'injected failure'); END
    """)
    connection.commit()
    with pytest.raises(sqlite3.IntegrityError, match="injected failure"):
        db.import_accounts("first@example.test----https://relay.example.test/first\n"
                           "second@example.test----https://relay.example.test/second", kind="icloud_relay")
    assert not connection.in_transaction
    db.set_setting("unrelated", "value")
    with sqlite3.connect(db.DB_PATH) as observer:
        assert observer.execute("SELECT COUNT(*) FROM outlook_accounts").fetchone()[0] == 0


def test_finished_workers_release_only_their_own_connections(temporary_database):
    db = temporary_database
    main_connection = db._conn()
    baseline = len(db._all_conns)

    def work():
        try:
            assert db.stats()["total"] == 0
        finally:
            db.close_thread_connections()

    workers = [threading.Thread(target=work) for _ in range(30)]
    for worker in workers:
        worker.start()
    for worker in workers:
        worker.join(timeout=5)
        assert not worker.is_alive()
    assert len(db._all_conns) == baseline
    assert main_connection.execute("SELECT 1").fetchone()[0] == 1
